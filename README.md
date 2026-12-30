## Three Ways to Use Eigenlog

### Option 1: Expressing Your Mind in Python Code (For Developers & Tinkurers)
If you prefer expressing your thoughts and cognitive reflections programmatically in Python, import the `Mind` class:

```python
from eigenlog import Mind

# Initialize your running mind
m = Mind()

# Reflect on your internal state using the expanded world ontology
m.reflect(
    subject="emotions",
    observation="Feeling centered and focused after clearing old clutter",
    measure="8/10",
    doubt="Can I sustain this clarity tomorrow?"
)

# Read and inspect your cognitive log as a Pandas DataFrame
print(m.read())

# Check unresolved doubts or epistemic drift
print(m.open_doubts())
```

### Option 2: The Interactive CLI Practice (For Direct Reflection)
If you just want an interactive command prompt to log reflections on the fly without writing code each time:

```bash
python3 interactive_mind.py
```

### Option 3: The Localhost Web UI (NiceGUI)
A quiet, loopback-only glass-free web interface with local fonts, no CDN and no external assets:

```bash
bash web/run.sh          # serves http://127.0.0.1:5000
```

The optional local critic requires `llama-server` on `127.0.0.1:8080`; `LMS_URL` is enforced loopback-only, so reflections cannot be sent off-host.

## Features
- **Expanded World Ontology:** Covers body, brain, emotions (joy, fear, anger, sadness), spirit, love, grief, betrayal, culture, technology, and more (20 categories / 165 words).
- **100% Local & Private:** No cloud sync, no tracking, no AI telemetry—your thoughts stay strictly on your machine. The web UI binds to `127.0.0.1:5000`, the local LLM critic is loopback-only (`LMS_URL` rejects non-loopback hosts and redirects), and the database is `0o600` and unencrypted at rest (rely on full-disk encryption).
- **SQLite storage with a Pydantic schema:** Entries live in `eigenlog.db` and every row is validated against a `LogEntry` model on read and write, so the columns cannot silently drift. Legacy `log.csv` files are imported automatically on first run and renamed to `log.csv.migrated`.
- **Local retrieval without embeddings:** SQLite FTS5 BM25 ranking via sync triggers, with substring fallback and ontology hints (`semantic.py`).
- **SQL Support:** Query your logs directly (`sqlite3 eigenlog.db "SELECT * FROM entries WHERE subject='emotions'"`).
- **Honest readiness gating:** Drift detection stays explicitly deferred until 30 real entries (`feature_readiness`), so small samples are never read as signal.
- **Verified claims + CI drift gate:** `claims.md` classifies 21 claims as verified / unverified / contested; verified claims execute real checks via `post_claims.py`, and `.github/workflows/claim-drift.yml` fails CI if the register drifts from the code or shrinks. Run `python -m pytest tests -q` (24 tests) and `python post_claims.py` locally.

## Who is this for?
- **Technical users:** Run the Python, SQL, and Bash scripts to query your cognitive state, track epistemic drift, and manage your ontology.
- **Everyone else:** Run `python3 interactive_mind.py` and answer the prompts. Each entry is stored in `eigenlog.db`, which you can open with any SQLite browser (e.g. `sqlitebrowser`, DB Browser for SQLite). You don't need to write a line of code.

## Privacy & Data Sovereignty
> **WARNING: This tool logs highly sensitive, unfiltered personal data. Ensure your disk is fully encrypted (e.g., using LUKS on Linux, FileVault on macOS, or BitLocker on Windows). Your log files are created with strictly locked owner-only permissions (`0o600`). Keep them secure.**

`eigenlog.db` is written with `0o600` and is ignored by git (along with `.eigenlog_config`), so a clone never carries anyone's entries.

This tool is ultimately private and unrecorded. There is no cloud, no login, no AI reading your entries, and no telemetry. Your reflections live exclusively on your local machine. In a world where your thoughts are treated as training data, Eigenlog is just a mirror. It doesn't phone home, because it doesn't have a phone.