"""eigenlog.py: a mind you can run.
The shipped demo log is invented, not a record of real days.
It keeps a map of categories, a log of reflections, a register of claims with honest statuses, and a record of what did not fit the map.
"""
import copy
import re
import sqlite3
from datetime import date
import pandas as pd

UNKNOWN = None
NOT_APPLICABLE = "n/a"
STATUSES = ("verified", "unverified", "contested")
COLUMNS = ["id", "when", "subject", "observation", "measure", "doubt", "struggle", "resolved"]

WORLD_REFERENCES = {
    "Somatic & Self": ["body", "health", "energy", "desire", "mortality", "rest"],
    "Relational & Social": ["family", "friendship", "romance", "community", "betrayal", "boundaries"],
    "Cognitive & Epistemic": ["frameworks", "bias", "logic", "uncertainty", "memory", "truth"],
    "Emotional & Psychological": ["grief", "awe", "obsession", "resentment", "peace", "catharsis"],
    "Temporal & Existential": ["time", "legacy", "growth", "decay", "purpose", "spirit", "presence"],
    "Systemic & External": ["culture", "economics", "technology", "nature", "art", "data", "infrastructure"],
    "Meta & Process": ["quant", "qual", "reflection", "action", "silence", "flow", "friction"]
}

WORLD = {
    "body": {
        "human": ["organs", "emotions", "thoughts", "behaviours", "sleep", "energy", "tension"],
        "brain": ["amygdala", "prefrontal cortex", "eyes", "neurons", "neurotransmitters", "fatigue"]
    },
    "family": {
        "pa": UNKNOWN, "ma": UNKNOWN, "g-ma": UNKNOWN, "g-pa": UNKNOWN, 
        "step-pa": NOT_APPLICABLE, "sis": UNKNOWN, "partner": UNKNOWN, "children": UNKNOWN
    },
    "universe": ["planets", "animals", "aliens", "stars", "nature", "physics"],
    "quant": ["maths", "ratio", "measured truth", "statistics", "time metrics"],
    "qual": ["feel", "beauty", "texture", "touch", "resonance", "harmony"],
    "frameworks": ["subject", "variables", "parameters", "debatable inputs", "models"],
    "culture": ["subconscious", "repeated stories", "ancient civilisation", "accumulated wisdom", "society"],
    "electronics": ["functions", "surveillance", "tech", "binaries", "high systems", "code", "ai"],
    "bias": ["value judgement", "positivism", "acceptance", "rights", "pre-existing catechism", "blind spots"],
    "art": ["words", "painting", "sports", "program", "music", "expression"],
    "time": {"past": 1, "present": 0, "future": -1, "urgency": 2, "patience": -2},
    "meaning": ["metaphor", "logic", "illogic", "interpreted truth", "phone: a universe portal in a universe", "purpose"],
    "data": list(STATUSES),
    "love": {
        "feelings": ["strong feelings", "attraction", "obsession", "warmth", "safety"], 
        "conduct": ["care", "duty", "discipline", "big heart", "vulnerability"], 
        "what happens": ["hurt", "surprise", "delayed reciprocity", "healing"], 
        "why": ["inclusive reasons", "connection", "shared reality"]
    },
    "grief": ["repeated reminiscence", "nostalgia", "missing for the individual", "wishful idealism of the person", "acceptance of loss"],
    "betrayal": ["indirect sensitive information", "action < words", "egoism > altruism", "disrespect for time", "devaluation of the partner", "inequitable representation of reality"],
    "real experience": ["much unquantifiable data", "pronunciation", "self-behaving", "movement", "intersection of emotions with body"],
    "emotions": {
        "joy": ["excitement", "gratitude", "relief", "peace"],
        "fear": ["anxiety", "doubt", "hesitation", "threat detection"],
        "anger": ["frustration", "boundary violation", "impatience", "drive"],
        "sadness": ["melancholy", "loss", "loneliness", "reflection"]
    },
    "spirit": ["intuition", "flow", "alignment", "existential peace", "curiosity"],
    "other": [],
}

HUMAN = {"gender": UNKNOWN, "value": "okay", "quant": ["money", "critical thinking", "illusory useful tools"], "qual": ["looks", "mental state", "real experience"], "ethics": ["care", "deontology", "consequence"]}
THOUGHTS = ["bias", "available data", "context", "receipt of data", "reaction"]

def flatten(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from flatten(value)
    elif isinstance(node, list):
        for item in node:
            yield from flatten(item)
    elif isinstance(node, str):
        yield node


_NUM_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_RATIO_PATTERN = re.compile(
    r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*/\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))$"
)


def _parse_measure(value):
    """Return a float for a numeric measure, else None.

    '8/10' is read as the fraction 0.8; a bare number is taken as-is.
    Qualitative text and missing values are deliberately not guessed at.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if pd.notna(value) else None
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none", "n/a", "na"):
        return None
    match = _RATIO_PATTERN.match(text)
    if match:
        denominator = float(match.group(2))
        return float(match.group(1)) / denominator if denominator else None
    if _NUM_PATTERN.match(text):
        return float(text)
    return None


def _numeric_measures(series):
    """Return (numeric Series, dropped list) without silently losing text."""
    numeric = series.map(_parse_measure)
    dropped = [
        {"index": int(idx), "measure": str(value)}
        for idx, value in series.items()
        if value is not None and pd.notna(value) and _parse_measure(value) is None
    ]
    return pd.to_numeric(numeric, errors="coerce"), dropped


class Mind:
    def __init__(self, world=None):
        self.world = copy.deepcopy(WORLD if world is None else world)
        self.entries, self.claims = [], []
        self.surprises, self.misses = [], []
        self.definitions = {}

    def reflect(self, subject, observation, measure=None, doubt=None, struggle=None, when=None):
        next_id = max((e["id"] for e in self.entries), default=-1) + 1
        entry = {"id": next_id, "when": when or date.today().isoformat(), "subject": subject, "observation": observation, "measure": measure, "doubt": doubt, "struggle": struggle, "resolved": False}
        self.entries.append(entry)
        return entry["id"]

    def get_last_entry(self, subject):
        matches = [e for e in self.entries if e["subject"] == subject]
        return matches[-1] if matches else None

    def claim(self, text, status="unverified", test=None, source=None, from_entry=None):
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if status == "verified" and not (test and source):
            raise ValueError("a verified claim needs a test and a source")
        self.claims.append({"text": text, "status": status, "test": test, "source": source, "from_entry": from_entry})

    def define(self, term, meaning, from_entry=None):
        if term not in self.known():
            raise ValueError(f"{term!r} is not in the map")
        self.definitions[term] = meaning
        if from_entry is not None:
            entry = self.entries[from_entry]
            if entry["doubt"] is None or entry["resolved"]:
                raise ValueError("that entry has no open doubt")
            entry["resolved"] = True

    def resolve_doubt(self, entry_id, resolution, status="unverified", test=None, source=None):
        entry = self.entries[entry_id]
        if entry["doubt"] is None:
            raise ValueError("that entry has no doubt")
        if entry["resolved"]:
            raise ValueError("that doubt is already resolved")
        entry["resolved"] = True
        self.claim(resolution, status, test, source, from_entry=entry_id)

    def surprise(self, subject, expected, actual):
        if expected != actual:
            self.surprises.append({"subject": subject, "expected": expected, "actual": actual})

    def read(self, subject=None):
        log = pd.DataFrame(self.entries, columns=COLUMNS)
        log["when"] = pd.to_datetime(log["when"])
        return log if subject is None else log[log["subject"] == subject]

    def open_doubts(self):
        log = self.read()
        return log[log["doubt"].notna() & ~log["resolved"].astype(bool)]

    def change(self, subject):
        log = self.read(subject).sort_values("when")
        numeric, dropped = _numeric_measures(log["measure"])
        out = numeric.diff()
        out.attrs["dropped_measures"] = dropped
        return out

    def human(self):
        return pd.DataFrame([HUMAN])

    def known(self):
        return set(flatten(self.world))

    def orphans(self, concepts):
        missing = [c for c in concepts if c not in self.known()]
        self.misses.extend(m for m in missing if m not in self.misses)
        return missing

    def overlaps(self):
        seen = {}
        for category, content in self.world.items():
            for word in set(flatten(content)):
                seen.setdefault(word, []).append(category)
        return {w: c for w, c in seen.items() if len(c) > 1}

    def park(self, concept):
        if concept not in self.known():
            self.world["other"].append(concept)

    def pressure(self):
        n = len(self.entries)
        return {"unplaced concepts seen": len(self.misses), "parked in other": len(self.world["other"]), "surprise rate": len(self.surprises) / n if n else None}

    def query(self, sql):
        con = sqlite3.connect(":memory:")
        self.read().to_sql("log", con, index=False)
        return pd.read_sql(sql, con)

    def save(self, path="log.csv"):
        import os
        out = self.read()
        out["resolved"] = out["resolved"].astype(int)
        out.to_csv(path, index=False)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

if __name__ == "__main__":
    mind = Mind()
    assert pd.DataFrame({"a": ["x", None]})["a"].isna().tolist() == [False, True]
    mind.claim("isna() flags None in a text column", "verified", test="pd.DataFrame({'a': ['x', None]})['a'].isna()", source="ran it")
    assert mind.orphans(["stars", "dreams"]) == ["dreams"]
    mind.claim("orphans() returns concepts missing from the map", "verified", test="mind.orphans(['stars', 'dreams'])", source="ran it")
    assert mind.overlaps() == {}
    assert all(w == w.strip() for w in flatten(WORLD))
    assert set(mind.world["data"]) == set(STATUSES)
    
    mind.claim("relaxed is a state, not a relief", "unverified", test="mind.change(...) on heavy days that end relaxed")
    mind.claim("obsession belongs inside love, not beside it", "contested")
    mind.claim("culture holds an individual layer and collective ones", "contested")
    mind.claim("betrayal is scoped to a partner while love is not", "contested")
    
    truth = mind.reflect("truth", "kept under quant as measured, under meaning as interpreted", 5, "which test decides which kind a claim is?")
    mind.resolve_doubt(truth, "truth is both measured and interpreted", "contested")
    
    a = mind.reflect("love", "inclusive reasons: meaning unclear", None, "what did I mean by it?")
    mind.define("inclusive reasons", "multiple reasons acting accordingly together", from_entry=a)
    b = mind.reflect("real experience", "self-behaving: meaning unclear", None, "behaving how, towards whom?")
    mind.define("self-behaving", "the personality that exists not in quantity", from_entry=b)
    mind.claim("inclusive reasons sits under love's 'why' group", "unverified")
    assert len(mind.definitions) == 2
    
    # Three invented example days, to test the state-or-relief idea. Replace with real ones.
    mind.reflect("somatic & self", "heavy fatigue after long coding sprint", 8, when="2026-11-05")
    mind.reflect("cognitive & epistemic", "clarity on sqlite data sovereignty", 4, when="2026-11-06")
    mind.reflect("emotional & psychological", "calm acceptance of architectural trade-offs", 3, "state or relief?", when="2026-11-07")
    assert mind.change("somatic & self").dropna().tolist() == []
    assert mind.change("cognitive & epistemic").dropna().tolist() == []
    
    mind.orphans(["dreams"])
    mind.park("dreams")
    mind.surprise("example commute", expected="on time", actual="late")
    
    numeric, dropped = _numeric_measures(pd.Series(["8/10", "calm", None, 5]))
    assert numeric.iloc[0] == 0.8 and pd.isna(numeric.iloc[1]) and numeric.iloc[3] == 5.0
    assert [d["measure"] for d in dropped] == ["calm"]

    print("All assertions passed. Eigenlog is ready.")