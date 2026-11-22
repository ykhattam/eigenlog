"""eigenlog web — a quiet, localhost-only reflection UI.

Rebuilt from zero to match logo/logo.jpeg: paper background, slate ink,
thin rules, flat cards, one geometric mark. No glass, no gradients, no CDN.

Privacy: binds to 127.0.0.1 only. No telemetry, no cloud, no external assets.
The database and logo are served from disk; the LLM runs on localhost.
"""
import os
import sys
import html as html_mod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nicegui import app, ui
from interactive_mind import PersistentMind
from ai_critic import critique, check_server, LOCAL_MODEL_NAME
from semantic import relevant_entries, suggest_category, measure_coverage, feature_readiness
from eigenlog import flatten

DB_PATH = os.path.join(ROOT, "eigenlog.db")
mind = PersistentMind(db_path=DB_PATH)

# Local assets only — no CDN, no network fetch.
app.add_static_files("/logo", os.path.join(ROOT, "logo"))
app.add_static_files("/fonts", os.path.join(ROOT, "fonts"))
LOGO_URL = "/logo/logo.jpeg"
FAVICON = os.path.join(ROOT, "logo", "favicon.png")

# ---------------------------------------------------------------------------
# Theme — one source of truth. Quasar color props are never set on controls,
# so these rules (with !important where Quasar has a base style) always win.
# ---------------------------------------------------------------------------
ui.add_css("""
/* Outfit — the logo's geometric sans: open e, clean curves, those proportions.
   Real variable TTF outlines served from ./fonts: no rasterisation, no
   compression, no smoothness loss. Plus Jakarta Sans is the local fallback. */
@font-face {
  font-family: "Outfit";
  src: url("/fonts/Outfit%5Bwght%5D.ttf") format("truetype");
  font-weight: 100 900; font-style: normal; font-display: swap;
}
@font-face {
  font-family: "Plus Jakarta Sans";
  src: url("/fonts/PlusJakartaSans%5Bwght%5D.ttf") format("truetype");
  font-weight: 200 800; font-style: normal; font-display: swap;
}

:root {
  --paper:   #f4f3ee;
  --surface: #fdfcf8;
  --ink:     #2f4356;
  --ink-dim: #6e7c89;
  --line:    #d9d9d2;
  --line-2:  #eae9e2;
  --fill:    #ffffff;
  --ok:      #3f7d5a;
  --err:     #a4504c;
  --font: "Outfit", "Plus Jakarta Sans", "Trebuchet MS", "Segoe UI", sans-serif;
}

* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 32px 18px 56px;
  background: var(--paper);
  color: var(--ink);
  font-family: var(--font);
  font-size: 15px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
}

/* --- shell ------------------------------------------------------------- */
.shell { width: 100%; max-width: 1120px; margin: 0 auto; }
.masthead { text-align: center; margin-bottom: 26px; }
.brand { width: 168px; height: 168px; object-fit: contain; margin: 0 auto 14px; }
.privacy-note {
  color: var(--ink-dim); font-size: 0.72rem; font-weight: 600;
  letter-spacing: 0.14em; text-transform: uppercase; margin: 14px 0 0;
}
.cols { display: flex; gap: 22px; align-items: flex-start; }
.col-main { flex: 1 1 auto; min-width: 0; }
.col-side { width: 260px; flex: 0 0 260px; }

/* --- cards -------------------------------------------------------------- */
.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 24px;
  margin-bottom: 20px;
}
.card > h2 {
  margin: 0 0 18px;
  font-size: 1rem; font-weight: 700; letter-spacing: 0.01em;
  color: var(--ink);
}

/* --- typography --------------------------------------------------------- */
.field { width: 100%; margin-bottom: 16px; }
.field-label {
  display: block; margin: 0 0 6px;
  font-size: 0.72rem; font-weight: 700; color: var(--ink);
  letter-spacing: 0.08em; text-transform: uppercase;
}
.hint { font-size: 0.82rem; color: var(--ink-dim); margin: 0 0 14px; }

/* --- inputs: normalise Quasar's field chrome --------------------------- */
.q-field { margin: 0; padding: 0; }
.q-field__control {
  background: var(--fill) !important;
  border: 1px solid var(--line) !important;
  border-radius: 10px !important;
  padding: 0 12px !important;
  min-height: 40px !important;
  box-shadow: none !important;
}
.q-field__control:hover, .q-field--focused .q-field__control {
  border-color: var(--ink-dim) !important;
}
.q-field__native, .q-field__input, textarea.q-field__native {
  color: var(--ink) !important;
  font-family: var(--font) !important;
  font-size: 0.9rem !important;
  line-height: 1.5 !important;
  padding: 10px 0 !important;
  min-height: 40px !important;
}
.q-placeholder { color: var(--ink-dim) !important; opacity: 0.8; }
.q-field__label { display: none !important; }
.q-field__append, .q-field__prepend { display: none !important; }

/* --- buttons & chips (created with color=None) -------------------------- */
.btn {
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 10px; padding: 9px 18px;
  font-family: var(--font); font-size: 0.82rem; font-weight: 700;
  letter-spacing: 0.06em; text-transform: uppercase;
  border: 1px solid var(--ink) !important; cursor: pointer;
  background: var(--ink) !important; color: #fff !important;
  box-shadow: none !important; transition: background 0.15s, color 0.15s;
}
.btn:hover { background: #41586e !important; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.btn.secondary {
  background: var(--surface) !important; color: var(--ink) !important;
  border-color: var(--line) !important;
}
.btn.secondary:hover { background: var(--line-2) !important; }
.btn.block { width: 100%; }

.chip {
  display: inline-flex; align-items: center;
  padding: 5px 12px; border-radius: 8px; cursor: pointer;
  font-family: var(--font); font-size: 0.72rem; font-weight: 600;
  background: var(--surface) !important; color: var(--ink-dim) !important;
  border: 1px solid var(--line) !important;
  box-shadow: none !important; transition: background 0.15s, color 0.15s;
}
.chip:hover { color: var(--ink) !important; border-color: var(--ink-dim) !important; }
.chip.active {
  background: var(--ink) !important; color: #fff !important;
  border-color: var(--ink) !important;
}

.switch-label { font-size: 0.82rem; color: var(--ink); margin: 4px 0 14px; }

/* --- status ------------------------------------------------------------- */
#status {
  display: inline-flex; align-items: center; gap: 8px;
  padding: 5px 14px; border-radius: 999px;
  border: 1px solid var(--line); background: var(--surface);
  font-size: 0.72rem; font-weight: 600; color: var(--ink-dim);
}
#status.ok { color: var(--ok); border-color: rgba(63,125,90,0.35); }
#status.down { color: var(--err); border-color: rgba(164,80,76,0.35); }
.dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
@keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.4; } }

/* --- log entries -------------------------------------------------------- */
.entry {
  background: var(--fill); border: 1px solid var(--line-2);
  border-radius: 10px; padding: 14px 16px; margin-bottom: 8px;
}
.entry-meta {
  display: flex; justify-content: space-between; align-items: baseline;
  gap: 8px; margin-bottom: 6px;
  font-size: 0.72rem; color: var(--ink-dim);
}
.entry-subject {
  font-weight: 700; color: var(--ink);
  text-transform: uppercase; letter-spacing: 0.06em; font-size: 0.72rem;
}
.entry-obs { margin: 0; font-size: 0.88rem; color: var(--ink); white-space: pre-wrap; }
.entry-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.tag {
  font-size: 0.66rem; padding: 2px 8px; border-radius: 7px;
  background: var(--line-2); color: var(--ink-dim);
}
.empty { text-align: center; color: var(--ink-dim); padding: 30px 0; font-size: 0.85rem; }

.critique-box {
  margin-top: 12px; min-height: 3rem; white-space: pre-wrap;
  font-family: var(--font); font-size: 0.88rem; color: var(--ink);
  background: var(--fill); border: 1px solid var(--line-2);
  border-radius: 10px; padding: 14px 16px;
}
.critique-box:empty { display: none; }
.msg { font-size: 0.8rem; margin: 8px 0 0; color: var(--ink-dim); }
.msg.ok { color: var(--ok); }
.msg.err { color: var(--err); }

.side-card {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 14px; padding: 16px; text-align: center;
}
.side-card .icon {
  width: 38px; height: 38px; margin: 0 auto 10px;
  border-radius: 10px; background: var(--line-2); color: var(--ink);
  display: grid; place-items: center; font-size: 1.2rem;
}
.side-card h3 {
  margin: 0 0 4px; font-size: 0.72rem; font-weight: 700;
  color: var(--ink); text-transform: uppercase; letter-spacing: 0.08em;
}
.side-card p { margin: 0; font-size: 0.78rem; color: var(--ink-dim); }

/* --- world map ---------------------------------------------------------- */
.world-cats { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 12px; }
.world-chip { font-size: 0.66rem; padding: 4px 9px; }
.world-detail {
  white-space: pre-wrap; font-size: 0.78rem; color: var(--ink);
  background: var(--fill); border: 1px solid var(--line-2);
  border-radius: 8px; padding: 10px 12px; min-height: 2.5rem;
}
.world-hints {
  white-space: pre-wrap; font-size: 0.76rem; color: var(--ink-dim);
  margin-top: 8px; min-height: 1rem;
}

footer {
  margin-top: 30px; padding-top: 18px;
  border-top: 1px solid var(--line);
  font-size: 0.68rem; color: var(--ink-dim);
  letter-spacing: 0.06em; text-transform: uppercase; text-align: center;
}
footer a { color: var(--ink); text-decoration: none; border-bottom: 1px solid var(--line); }

@media (max-width: 900px) {
  .cols { flex-direction: column; }
  .col-side { width: 100%; flex: 1 1 auto; }
}
@media (max-width: 760px) {
  body { padding: 18px 12px 40px; }
  .brand { width: 120px; height: 120px; }
  .card { padding: 18px; }
}
@media (prefers-reduced-motion: reduce) {
  .btn, .chip, .dot { transition: none !important; animation: none !important; }
}
""", shared=True)

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
HEAT_LEVEL = 2
EPISTEMIC_TAG = "hypothesis"
COLD_MODE = False  # True suppresses the LLM call entirely, as in CLI mode 3.

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def esc(s):
    return html_mod.escape("" if s is None else str(s), quote=True)


def fmt_date(iso):
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(iso)).strftime("%b %d, %Y %I:%M %p")
    except Exception:
        return str(iso)


def render_count_svg(count):
    """One static curve per retrieved entry; only the count is real."""
    if not count:
        return ""
    paths = []
    for i in range(int(count)):
        first = 22 + (i * 9) % 54
        second = 78 - (i * 9) % 54
        paths.append(
            f'<path d="M 8,50 C 36,{first} 64,{second} 92,50" '
            'stroke="rgba(47,67,86,0.35)" stroke-width="1.4" fill="none"/>'
        )
    return (
        '<svg viewBox="0 0 100 62" width="100%" height="48" '
        'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        + "".join(paths)
        + f'<text x="50" y="60" font-size="9" fill="#6e7c89" '
          f'text-anchor="middle">{int(count)} past reflections retrieved</text></svg>'
    )


def set_msg(el, text, kind=""):
    el.text = text or ""
    el.classes(add="msg" + (f" {kind}" if kind else ""), remove="ok err")


def update_readiness():
    status = feature_readiness(mind)
    readiness_msg.text = status["note"]
    readiness_msg.classes("msg ok" if status["drift_enabled"] else "msg err")


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
async def load_status():
    if check_server():
        status_pill.classes("ok", remove="down")
        status_dot.classes("dot")
        status_text.text = f"Local LLM online — {LOCAL_MODEL_NAME.split('/')[-1]}"
    else:
        status_pill.classes("down", remove="ok")
        status_dot.classes("dot")
        status_text.text = "Local LLM server not reachable — start llama-server on 127.0.0.1:8080"


async def load_entries():
    entries_container.clear()
    try:
        log = mind.read()
    except Exception:
        with entries_container:
            ui.label("Unable to load entries.").classes("empty")
        return
    if log.empty:
        with entries_container:
            ui.label("No reflections yet. Log your first thought below.").classes("empty")
        return
    for _, r in log.iloc[::-1].iterrows():
        with entries_container:
            with ui.element("div").classes("entry"):
                with ui.element("div").classes("entry-meta"):
                    ui.label(esc(r["subject"])).classes("entry-subject")
                    ui.label(fmt_date(r["when"]))
                ui.label(esc(r["observation"])).classes("entry-obs")
                with ui.element("div").classes("entry-tags"):
                    ui.label(esc(r["subject"])).classes("tag")
                    if r["doubt"]:
                        ui.label("doubt").classes("tag")
                    if r["measure"]:
                        ui.label(f"measure: {esc(r['measure'])}").classes("tag")
                    if r["resolved"]:
                        ui.label("resolved").classes("tag")


async def load_related():
    """Rank past entries with local SQLite FTS5 — no embeddings, no network."""
    related_container.clear()
    related_knot.set_content("")
    query = (related_input.value or "").strip()
    if not query:
        with related_container:
            ui.label("Enter a phrase above to find related entries.").classes("empty")
        return
    try:
        hits = relevant_entries(DB_PATH, query, k=4)
    except Exception:
        with related_container:
            ui.label("Unable to search entries.").classes("empty")
        return
    if not hits:
        with related_container:
            ui.label("No related entries yet.").classes("empty")
        return
    related_knot.set_content(render_count_svg(len(hits)))
    for hit in hits:
        with related_container:
            with ui.element("div").classes("entry"):
                with ui.element("div").classes("entry-meta"):
                    ui.label(esc(hit["subject"])).classes("entry-subject")
                    ui.label(fmt_date(hit["when"]))
                observation = " ".join(str(hit["observation"] or "").split())
                if len(observation) > 180:
                    observation = observation[:180].rstrip() + "…"
                ui.label(esc(observation)).classes("entry-obs")


async def load_prior_entry():
    """Last entry for this subject, shown as read-only context, never as input."""
    subj = (subject_input.value or "general").strip() or "general"
    last = mind.get_last_entry(subj)
    prior_container.clear()
    if not last:
        prior_summary.text = "No prior entry for this subject yet."
        with prior_container:
            ui.label("Log one, then look back.").classes("empty")
        return
    prior_summary.text = f"{fmt_date(last['when'])} · how has your understanding evolved?"
    with prior_container:
        ui.label(esc(last["observation"])).classes("entry-obs")
        with ui.element("div").classes("entry-tags"):
            if last.get("measure"):
                ui.label(f"measure: {esc(last['measure'])}").classes("tag")
            if last.get("doubt"):
                ui.label("doubt").classes("tag")
            if last.get("struggle"):
                ui.label("struggle").classes("tag")


def build_reflection(subject, observation, measure, doubt, struggle, epistemic_tag):
    """Pure helper: assemble a reflection payload, with no UI and no I/O."""
    return {
        "subject": (subject or "").strip() or "general",
        "observation": f"[{epistemic_tag}] {observation.strip()}",
        "measure": (measure or "").strip() or None,
        "doubt": (doubt or "").strip() or None,
        "struggle": (struggle or "").strip() or None,
    }


async def do_reflect():
    obs = observation_input.value.strip()
    if not obs:
        set_msg(form_msg, "Observation cannot be empty.", "err")
        return
    fields = build_reflection(
        subject_input.value, obs, measure_input.value, doubt_input.value,
        struggle_input.value, EPISTEMIC_TAG,
    )
    subj = fields["subject"]
    await load_prior_entry()

    reflect_btn.disable()
    reflect_btn.text = "Logging…"
    set_msg(form_msg, "", "")

    try:
        eid = mind.reflect(**fields)
        subject_input.value = ""
        observation_input.value = ""
        measure_input.value = ""
        doubt_input.value = ""
        struggle_input.value = ""
        set_msg(form_msg, f"Logged reflection #{eid}.", "ok")
        notes = []
        if subj not in mind.known():
            hints = suggest_category(mind, subj, limit=3)
            if hints:
                notes.append("Map hints (heuristic, verify yourself): " + ", ".join(
                    f"{h['term']} → {', '.join(h['categories'])} "
                    f"[{h['confidence']} {h['score']:.2f}]" for h in hints
                ))
        coverage = measure_coverage(mind, subject=subj)
        if coverage["dropped"]:
            notes.append(
                f"{len(coverage['dropped'])} qualitative measure(s) kept as text, "
                "excluded from change()."
            )
        map_msg.text = " · ".join(notes)
        update_readiness()
        await load_entries()
        if (related_input.value or "").strip():
            await load_related()
    except Exception as e:
        set_msg(form_msg, f"Failed to log: {e}", "err")
    finally:
        reflect_btn.enable()
        reflect_btn.text = "Log Reflection"


async def do_critique():
    obs = critique_obs.value.strip()
    if not obs:
        critique_out.text = "Enter an observation first."
        return
    subj = (critique_subj.value or "general").strip()

    critique_btn.disable()
    critique_btn.text = "Asking local LLM…"
    critique_out.text = ""

    if COLD_MODE:
        critique_out.text = (
            "Cold Mode is on: no language-model call was made. "
            "This reflection stays entirely unassisted."
        )
        critique_btn.enable()
        critique_btn.text = "Get Critique"
        return

    if not check_server():
        critique_out.text = "Local LLM server not reachable at http://127.0.0.1:8080"
        critique_btn.enable()
        critique_btn.text = "Get Critique"
        return

    try:
        related = relevant_entries(DB_PATH, f"{subj} {obs}", k=3)
        critique_out.text = critique(
            observation=obs,
            subject=subj,
            world_keys=list(mind.world.keys()),
            heat_level=HEAT_LEVEL,
            epistemic_tag=EPISTEMIC_TAG,
            context_entries=related,
        )
    except Exception as e:
        critique_out.text = f"Critique failed: {e}"
    finally:
        critique_btn.enable()
        critique_btn.text = "Get Critique"


def set_active(el, on):
    """NiceGUI 4: classes(add=..., remove=...) take class-name strings."""
    el.classes(add="active") if on else el.classes(remove="active")


def set_heat(val):
    global HEAT_LEVEL
    HEAT_LEVEL = val
    for c in heat_chips:
        set_active(c, c.props.get("data-val") == str(val))


def set_tag(tag):
    global EPISTEMIC_TAG
    EPISTEMIC_TAG = tag


def set_cold_mode(value):
    """Cold Mode means no language-model call at all, not merely no context."""
    global COLD_MODE
    COLD_MODE = bool(value)


def show_world(category):
    """Display one category's words from the map. Nothing is mutated."""
    node = mind.world.get(category)
    words = [str(w) for w in flatten(node)] if node is not None else []
    world_detail.text = (
        f"{category} ({len(words)}):\n" + " · ".join(words)
        if words else f"{category}: no words stored."
    )


def show_world_refs(subject):
    """Advisory map hints for the current subject — computed, never stored."""
    subj = (subject or "").strip()
    if not subj:
        world_hints.text = ""
        return
    hints = suggest_category(mind, subj, limit=3)
    if not hints:
        world_hints.text = f"No nearby map terms for “{subj}”."
        return
    world_hints.text = "Near the map: " + ", ".join(
        f"{h['term']} → {', '.join(h['categories'])} [{h['confidence']}]"
        for h in hints
    )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
@ui.page("/")
def index():
    global status_dot, status_text, status_pill
    global subject_input, observation_input, measure_input, doubt_input, struggle_input
    global reflect_btn, form_msg, map_msg
    global critique_obs, critique_subj, critique_btn, critique_out, cold_switch
    global entries_container, heat_chips, related_input, related_container, readiness_msg
    global related_knot, prior_container, prior_summary
    global world_detail, world_hints

    with ui.element("div").classes("shell"):
        # Masthead: the logo is the identity.
        with ui.element("div").classes("masthead"):
            ui.image(LOGO_URL).classes("brand")
            status_pill = ui.element("div").classes("ok").props("id=status")
            with status_pill:
                status_dot = ui.element("div").classes("dot").props("id=status-dot")
                status_text = ui.label("Checking local LLM server…").props("id=status-text")
            ui.label(
                "Owner-only permissions (0o600) · local SQLite · stored unencrypted"
            ).classes("privacy-note")

        with ui.element("div").classes("cols").props("id=main-row"):
            # Left column
            with ui.element("div").classes("col-main"):
                # Log form
                with ui.element("section").classes("card"):
                    ui.label("Log a reflection").classes("")
                    with ui.element("div").classes("field"):
                        ui.label("Subject / domain").classes("field-label")
                        subject_input = ui.input(
                            placeholder="e.g. emotions, work, code",
                            on_change=lambda e: show_world_refs(e.value),
                        ).classes("w-full")
                    with ui.element("div").classes("field"):
                        ui.label("Observation / thought").classes("field-label")
                        observation_input = ui.textarea(placeholder="What is on your mind?").classes("w-full")
                    with ui.element("div").classes("row").style(
                        "display:flex; gap:14px; align-items:flex-start"
                    ):
                        with ui.element("div").classes("field"):
                            ui.label("Measure (optional)").classes("field-label")
                            measure_input = ui.input(placeholder="e.g. 8/10, calm").classes("w-full")
                        with ui.element("div").classes("field"):
                            ui.label("Doubt (optional)").classes("field-label")
                            doubt_input = ui.input(placeholder="What is unresolved?").classes("w-full")
                    with ui.element("div").classes("field"):
                        ui.label("Struggle (optional)").classes("field-label")
                        struggle_input = ui.input(placeholder="Anything still stuck?").classes("w-full")

                    ui.label("Prior entry — read-only").classes("field-label")
                    prior_summary = ui.label("Enter a subject to see its last entry.").classes("msg")
                    prior_container = ui.column().classes("w-full")
                    ui.button("Recall last entry", color=None,
                              on_click=load_prior_entry).classes("btn secondary")

                    ui.label("Epistemic tag").classes("field-label").style("margin-top:18px")
                    with ui.row().classes("gap-2 wrap"):
                        tag_hyp = ui.chip("Hypothesis — open to friction", color=None)\
                            .props("data-tag=hypothesis").classes("chip active")
                        tag_subj = ui.chip("Subjective Truth — shielded", color=None)\
                            .props("data-tag=subjective").classes("chip")
                        tag_hyp.on("click", lambda: (
                            set_tag("hypothesis"),
                            set_active(tag_hyp, True),
                            set_active(tag_subj, False),
                        ))
                        tag_subj.on("click", lambda: (
                            set_tag("subjective truth"),
                            set_active(tag_subj, True),
                            set_active(tag_hyp, False),
                        ))

                    reflect_btn = ui.button("Log Reflection", color=None,
                                            on_click=do_reflect).classes("btn block")
                    form_msg = ui.label("").classes("msg")
                    map_msg = ui.label("").classes("msg")

                # Critic
                with ui.element("section").classes("card"):
                    ui.label("Local LLM critic").classes("")
                    ui.label("llama-server on 127.0.0.1:8080 · nothing leaves this machine.")\
                        .classes("hint")
                    with ui.element("div").classes("field"):
                        ui.label("Observation to critique").classes("field-label")
                        critique_obs = ui.textarea(placeholder="Paste an observation here…").classes("w-full")
                    with ui.element("div").classes("field"):
                        ui.label("Subject").classes("field-label")
                        critique_subj = ui.input(placeholder="e.g. emotions").classes("w-full")

                    cold_switch = ui.switch(
                        "Cold Mode — no language-model call",
                        value=False, on_change=lambda e: set_cold_mode(e.value),
                    ).classes("switch-label")

                    ui.label("Heat dial").classes("field-label")
                    with ui.row().classes("gap-2 wrap w-full"):
                        heat_chips = []
                        for val, label in [
                            (0, "Grammar & Logic"), (1, "Mirror"),
                            (2, "Dialectic"), (3, "Forensic"),
                        ]:
                            c = ui.chip(label, color=None).props(f"data-val={val}")\
                                .classes("chip" + (" active" if val == 2 else ""))
                            heat_chips.append(c)
                            c.on("click", lambda v=val, el=c: (
                                set_heat(v),
                                el.classes(add="active"),
                            ))

                    with ui.row().classes("gap-3 wrap").style("margin-top:18px"):
                        critique_btn = ui.button("Get Critique", color=None,
                                                 on_click=do_critique).classes("btn")
                        ui.button("Clear", color=None,
                                  on_click=lambda: (
                                      critique_obs.set_value(""),
                                      critique_out.set_text(""),
                                  )).classes("btn secondary")
                    critique_out = ui.label("").classes("critique-box")

            # Side column
            with ui.element("div").classes("col-side").props("id=side-rail"):
                with ui.element("div").classes("side-card"):
                    with ui.element("div").classes("icon").props("id=side-icon"):
                        ui.label("◎")
                    ui.label("Local only").classes("")
                    ui.label("127.0.0.1 · no cloud, no telemetry.").classes("")

                with ui.element("section").classes("card"):
                    ui.label("World map").classes("")
                    ui.label(
                        f"{len(mind.world)} categories · {len(set(flatten(mind.world)))} words"
                    ).classes("hint")
                    with ui.element("div").classes("world-cats"):
                        for category in mind.world:
                            c = ui.chip(category, color=None)\
                                .props(f"data-cat={category}").classes("chip world-chip")
                            c.on("click", lambda k=category: show_world(k))
                    world_detail = ui.label("Select a category to see its words.")\
                        .classes("world-detail")
                    world_hints = ui.label("").classes("world-hints")

                with ui.element("section").classes("card"):
                    ui.label("Your log").classes("")
                    entries_container = ui.column().classes("w-full")

                with ui.element("section").classes("card"):
                    ui.label("Related entries").classes("")
                    ui.label("Local SQLite search — no embeddings.").classes("hint")
                    related_knot = ui.html("").classes("w-full")
                    related_input = ui.input(placeholder="a phrase, a doubt, a subject")\
                        .classes("w-full")
                    ui.button("Find related", color=None,
                              on_click=load_related).classes("btn secondary block")
                    readiness_msg = ui.label("").classes("msg")
                    related_container = ui.column().classes("w-full")

        ui.label(
            "Eigenlog — local-first, 0o600 SQLite, no cloud.   |   "
            "CODE: github.com/ykhattam/eigenlog"
        ).classes("footer")

    # Initial load on real time (timers need the websocket event loop).
    ui.timer(0.5, load_status, once=True)
    ui.timer(0.6, update_readiness, once=True)
    ui.timer(0.7, load_entries, once=True)
    ui.timer(0.8, load_related, once=True)
    ui.timer(0.9, load_prior_entry, once=True)


if __name__ in ("__main__", "__nicegui_main__"):
    ui.run(
        host="127.0.0.1", port=5000, title="Eigenlog",
        favicon=FAVICON, reload=False,
    )
