"""Local-only retrieval and measure-handling tests (invented entries only)."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eigenlog import Mind
from interactive_mind import PersistentMind
from semantic import (
    relevant_entries,
    format_context,
    numeric_measures,
    measure_coverage,
    suggest_category,
    feature_readiness,
    filter_context,
    ensure_index,
)


@pytest.fixture
def mind(tmp_path):
    return PersistentMind(db_path=str(tmp_path / "eigenlog.db"))


def test_retrieval_finds_relevant_entry(mind):
    mind.reflect("emotions", "calm acceptance after a long walk", measure="8/10")
    mind.reflect("work", "debugging the FTS5 index trigger", measure="3")
    hits = relevant_entries(mind.db_path, "walk", k=2)
    assert hits and "long walk" in hits[0]["observation"]


def test_punctuation_query_is_safe(mind):
    mind.reflect("x", "plain observation about memory")
    assert relevant_entries(mind.db_path, '"broken (query) OR', k=3) is not None


def test_exclude_id(mind):
    mind.reflect("work", "sqlite fts5 indexing notes")
    mind.reflect("work", "sqlite fts5 indexing follow up")
    hits = relevant_entries(mind.db_path, "sqlite fts5", k=3, exclude_id=1)
    assert all(hit["id"] != 1 for hit in hits)


def test_index_synced_for_new_entries(mind):
    mind.reflect("code", "alpha uniqueword")
    assert relevant_entries(mind.db_path, "uniqueword", k=1)
    mind.reflect("code", "beta anotheruniqueword")
    assert relevant_entries(mind.db_path, "anotheruniqueword", k=1)


def test_numeric_measure_parsing(mind):
    mind.reflect("x", "one", measure="8/10")
    mind.reflect("x", "two", measure="calm")
    mind.reflect("x", "three", measure="5")
    numeric = numeric_measures(mind)
    assert numeric.iloc[0] == pytest.approx(0.8)
    assert pd.isna(numeric.iloc[1])
    assert numeric.iloc[2] == 5.0
    coverage = measure_coverage(mind)
    assert coverage["numeric"] == 2
    assert coverage["qualitative"] == 1


def test_change_records_dropped_measures(mind):
    mind.reflect("mood", "heavy", measure="8/10")
    mind.reflect("mood", "calm", measure="calm")
    out = mind.change("mood")
    assert len(out) == 2
    assert [d["measure"] for d in out.attrs["dropped_measures"]] == ["calm"]


def test_suggestions_are_advisory(mind):
    before = repr(mind.world)
    hints = suggest_category(mind, "emotion", limit=3)
    assert repr(mind.world) == before
    assert all("categories" in hint for hint in hints)
    assert not hasattr(mind, "links")


def test_exact_known_term_has_no_suggestion(mind):
    assert suggest_category(mind, "grief") == []


def test_format_context_truncates():
    text = format_context(
        [{"when": "2026-01-01", "subject": "x", "observation": "a" * 500}],
        max_chars=50,
    )
    assert "…" in text and len(text) < 120


def test_fts_triggers_exist_and_repair_themselves(mind):
    con = sqlite3.connect(mind.db_path)
    names = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    con.close()
    assert {"entries_fts_ai", "entries_fts_ad", "entries_fts_au"} <= names

    con = sqlite3.connect(mind.db_path)
    con.execute("DROP TRIGGER entries_fts_ai")
    con.commit()
    con.close()
    ensure_index(mind.db_path)

    con = sqlite3.connect(mind.db_path)
    names = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    con.close()
    assert "entries_fts_ai" in names


def test_fts_syncs_on_update_and_delete_without_restart(mind):
    mind.reflect("code", "alpha zebraunique")
    assert relevant_entries(mind.db_path, "zebraunique", k=1)

    con = sqlite3.connect(mind.db_path)
    con.execute("UPDATE entries SET observation='gamma wolfunique' WHERE id=0")
    con.commit()
    con.close()
    assert not relevant_entries(mind.db_path, "zebraunique", k=1)
    assert relevant_entries(mind.db_path, "wolfunique", k=1)

    con = sqlite3.connect(mind.db_path)
    con.execute("DELETE FROM entries WHERE id=0")
    con.commit()
    con.close()
    assert not relevant_entries(mind.db_path, "wolfunique", k=1)


def test_suggestions_carry_confidence(mind):
    hints = suggest_category(mind, "emotion", limit=5)
    assert hints
    assert all(hint["confidence"] in {"low", "medium", "high"} for hint in hints)
    assert hints[0]["score"] >= hints[-1]["score"]


def test_readiness_is_explicit_when_db_is_empty(mind):
    status = feature_readiness(mind)
    assert status["entries"] == 0
    assert status["drift_enabled"] is False
    assert "deferred" in status["note"].lower()


def test_shielded_entries_withheld_from_critic_context():
    entries = [
        {"observation": "[Hypothesis] testable claim", "subject": "x"},
        {"observation": "[Subjective Truth] raw feeling", "subject": "y"},
    ]
    safe, shielded = filter_context(entries)
    assert len(safe) == 1 and len(shielded) == 1
    assert "Subjective Truth" in shielded[0]["observation"]
