"""semantic.py: local-only retrieval and advisory helpers for Eigenlog.

Everything here runs in-process against the existing SQLite database. There
are no embeddings, no downloads, no cloud calls, and no new dependencies:
SQLite FTS5 handles retrieval and difflib/token overlap handles map hints.

The ontology helpers never mutate the mind's world map and never store links
between categories -- suggestions are computed on demand and discarded.
"""
import difflib
import re
import sqlite3

from eigenlog import _numeric_measures, flatten


# ---------------------------------------------------------------------------
# Measure quality (no sentiment model, no imputation)
# ---------------------------------------------------------------------------
def numeric_measures(mind, subject=None):
    """Numeric view of `measure` for one subject; qualitative text becomes NaN."""
    log = mind.read(subject)
    numeric, _ = _numeric_measures(log["measure"])
    return numeric


def measure_coverage(mind, subject=None):
    """Report how much of `measure` is actually usable as a number."""
    log = mind.read(subject)
    numeric, dropped = _numeric_measures(log["measure"])
    total = int(len(log))
    usable = int(numeric.notna().sum())
    missing = int(sum(
        value is None or (not isinstance(value, str) and not isinstance(value, (int, float)))
        or str(value).strip().lower() in ("", "nan", "none", "n/a", "na")
        for value in log["measure"].tolist()
    ))
    return {
        "total": total,
        "numeric": usable,
        "qualitative": len(dropped),
        "missing": missing,
        "dropped": dropped,
    }


# ---------------------------------------------------------------------------
# Advisory ontology hints (never stored, never a new link)
# ---------------------------------------------------------------------------
def _term_categories(mind):
    index = {}
    for category, content in mind.world.items():
        index.setdefault(category, set()).add(category)
        for word in flatten(content):
            index.setdefault(word, set()).add(category)
    return index


def suggest_category(mind, concept, limit=3):
    """Propose existing words near `concept`, with their categories.

    Advisory only: nothing is written back to mind.world and no relationship
    is stored. Exact hits return no suggestions.
    """
    term = str(concept).strip().lower()
    if not term:
        return []
    index = _term_categories(mind)
    if term in index:
        return []

    tokens = set(re.findall(r"\w+", term, flags=re.UNICODE))
    scored = []
    for word, categories in index.items():
        lowered = word.lower()
        ratio = difflib.SequenceMatcher(None, term, lowered).ratio()
        word_tokens = set(re.findall(r"\w+", lowered, flags=re.UNICODE))
        union = tokens | word_tokens
        overlap = len(tokens & word_tokens) / len(union) if union else 0.0
        score = max(ratio, overlap)
        if score >= 0.5:
            confidence = (
                "high" if score >= 0.8 else ("medium" if score >= 0.65 else "low")
            )
            scored.append({
                "term": word,
                "score": round(score, 3),
                "confidence": confidence,
                "categories": sorted(categories),
            })
    scored.sort(key=lambda item: (-item["score"], item["term"]))
    return scored[:limit]


# ---------------------------------------------------------------------------
# FTS5-backed retrieval over past entries (replaces embeddings entirely)
# ---------------------------------------------------------------------------
def _create_triggers(con):
    """Idempotent sync triggers; INSERT OR REPLACE fires delete + insert."""
    con.execute("""
        CREATE TRIGGER IF NOT EXISTS entries_fts_ai AFTER INSERT ON entries BEGIN
            INSERT INTO entries_fts(rowid, subject, observation, doubt)
            VALUES (new.id, new.subject, new.observation, new.doubt);
        END
    """)
    con.execute("""
        CREATE TRIGGER IF NOT EXISTS entries_fts_ad AFTER DELETE ON entries BEGIN
            INSERT INTO entries_fts(entries_fts, rowid, subject, observation, doubt)
            VALUES ('delete', old.id, old.subject, old.observation, old.doubt);
        END
    """)
    con.execute("""
        CREATE TRIGGER IF NOT EXISTS entries_fts_au AFTER UPDATE ON entries BEGIN
            INSERT INTO entries_fts(entries_fts, rowid, subject, observation, doubt)
            VALUES ('delete', old.id, old.subject, old.observation, old.doubt);
            INSERT INTO entries_fts(rowid, subject, observation, doubt)
            VALUES (new.id, new.subject, new.observation, new.doubt);
        END
    """)


def ensure_index(db_path):
    """Create/repair the FTS5 index and its triggers; verify live sync."""
    con = sqlite3.connect(db_path)
    try:
        exists = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='entries_fts'"
        ).fetchone()
        trigger_count = con.execute(
            "SELECT COUNT(*) FROM sqlite_master "
            "WHERE type='trigger' AND name LIKE 'entries_fts_%'"
        ).fetchone()[0]
        if not exists:
            con.execute(
                "CREATE VIRTUAL TABLE entries_fts USING fts5("
                "subject, observation, doubt, content='entries', content_rowid='id')"
            )
        # Rebuild if the index is new or triggers went missing while it existed.
        if not exists or trigger_count < 3:
            con.execute("INSERT INTO entries_fts(entries_fts) VALUES('rebuild')")
        _create_triggers(con)
        con.commit()
    finally:
        con.close()


def _tokens(text):
    return re.findall(r"\w+", str(text or ""), flags=re.UNICODE)


def _fts_query(text):
    """Quote every token so user punctuation cannot break FTS5 syntax."""
    return " OR ".join('"' + token.replace('"', '""') + '"' for token in _tokens(text)[:12])


def relevant_entries(db_path, query, k=3, exclude_id=None):
    """Return at most k past entries ranked by SQLite BM25 relevance."""
    ensure_index(db_path)
    tokens = _tokens(query)
    if not tokens:
        return []

    con = sqlite3.connect(db_path)
    try:
        rows = con.execute("""
            SELECT e.id, e.when_date, e.subject, e.observation, e.measure,
                   e.doubt, bm25(entries_fts) AS score
            FROM entries_fts
            JOIN entries e ON e.id = entries_fts.rowid
            WHERE entries_fts MATCH ?
            ORDER BY score ASC
            LIMIT ?
        """, (_fts_query(query), max(k + (1 if exclude_id is not None else 0), 0))).fetchall()
    except sqlite3.OperationalError as exc:
        # Tolerate only FTS5 query syntax failures; re-raise schema/index errors.
        if "fts5" in str(exc).lower() and "syntax" in str(exc).lower():
            rows = []
        else:
            raise
    finally:
        con.close()

    results = []
    for row in rows:
        if exclude_id is not None and row[0] == exclude_id:
            continue
        results.append({
            "id": row[0],
            "when": row[1],
            "subject": row[2],
            "observation": row[3],
            "measure": row[4],
            "doubt": row[5],
            "score": row[6],
        })
    if results:
        return results[:k]

    # Fallback for a database without usable FTS: plain local substring scoring.
    lowered = [token.lower() for token in tokens]
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(
            "SELECT id, when_date, subject, observation, measure, doubt FROM entries"
        ).fetchall()
    finally:
        con.close()
    scored = []
    for row in rows:
        if exclude_id is not None and row[0] == exclude_id:
            continue
        haystack = " ".join(str(part or "") for part in row[2:]).lower()
        hits = sum(1 for token in lowered if token in haystack)
        if hits:
            scored.append((hits, row))
    scored.sort(key=lambda item: -item[0])
    return [
        {
            "id": row[0], "when": row[1], "subject": row[2],
            "observation": row[3], "measure": row[4], "doubt": row[5],
            "score": None,
        }
        for _, row in scored[:k]
    ]


def format_context(entries, max_chars=240):
    """Compact text block for injecting retrieved entries into a local prompt."""
    lines = []
    for entry in entries or []:
        observation = " ".join(str(entry.get("observation") or "").split())
        if len(observation) > max_chars:
            observation = observation[:max_chars].rstrip() + "…"
        lines.append(
            f"- ({entry.get('when')}) [{entry.get('subject')}] {observation}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Explicit degradation + epistemic shielding
# ---------------------------------------------------------------------------
def feature_readiness(mind, minimum=30):
    """Make deferred statistical features visible instead of silently absent."""
    count = int(len(mind.read()))
    return {
        "entries": count,
        "minimum": minimum,
        "drift_enabled": count >= minimum,
        "note": (
            f"Drift detection deferred: {count}/{minimum} entries. "
            "Log more real days before reading trends as signal."
            if count < minimum else
            f"Drift detection available: {count} entries."
        ),
    }


def filter_context(entries):
    """Withhold shielded (Subjective Truth) reflections from dialectic context."""
    safe, shielded = [], []
    for entry in entries or []:
        text = str(entry.get("observation") or "").lower()
        tag = str(entry.get("epistemic_tag") or "").lower()
        if "[subjective truth]" in text or tag == "subjective truth":
            shielded.append(entry)
        else:
            safe.append(entry)
    return safe, shielded
