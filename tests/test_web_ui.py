"""Handler-level UI tests: execute the real event handlers, no browser needed.

The earlier "smoke test" only imported/compiled web/app.py, which cannot catch
NameErrors inside handlers. These tests execute do_reflect() with fake widgets
and a fake mind, plus an AST guard against un-instantiated handler inputs.
"""
import ast
import asyncio
import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
APP = ROOT / "web" / "app.py"


class _FakeElement:
    def __init__(self, value=""):
        self.value = value
        self.text = ""
        self.content = ""

    def classes(self, add=None, *, remove=None, toggle=None, replace=None):
        """Mirror NiceGUI 4's signature: passing add twice must raise TypeError."""
        return self

    def disable(self):
        self.enabled = False

    def enable(self):
        self.enabled = True

    def clear(self):
        return self

    def set_content(self, content):
        self.content = content

    def set_text(self, text):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeMind:
    def __init__(self, *args, **kwargs):
        self.world = {}
        self.calls = []
        self.last = None

    def reflect(self, **kwargs):
        self.calls.append(kwargs)
        return len(self.calls)

    def known(self):
        return set()

    def read(self, subject=None):
        return pd.DataFrame({"measure": []})

    def get_last_entry(self, subject):
        return self.last


@pytest.fixture
def web(monkeypatch):
    import interactive_mind

    monkeypatch.setattr(interactive_mind, "PersistentMind", _FakeMind)
    spec = importlib.util.spec_from_file_location("eigenlog_web_test", str(APP))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _is_widget_call(node):
    """ui.input(...).classes(...) is a chained call; inspect the whole subtree."""
    return any(
        isinstance(part, ast.Call)
        and isinstance(part.func, ast.Attribute)
        and part.func.attr in {"input", "textarea"}
        for part in ast.walk(node)
    )


def test_handler_input_globals_are_instantiated():
    tree = ast.parse(APP.read_text())
    instantiated = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_widget_call(node.value):
            instantiated |= {
                target.id for target in node.targets
                if isinstance(target, ast.Name)
            }
    referenced = set()
    for node in ast.walk(tree):
        # Handlers are async; ast.FunctionDef alone would silently skip them.
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith(("do_", "load_"))
        ):
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Name)
                    and isinstance(sub.ctx, ast.Load)
                    and sub.id.endswith("_input")
                ):
                    referenced.add(sub.id)
    assert referenced and referenced <= instantiated, (
        f"handler references un-instantiated inputs: {sorted(referenced - instantiated)}"
    )


def test_build_reflection_is_pure(web):
    payload = web.build_reflection(
        "  emotions ", "  tired  ", " 8/10 ", " why ", " stuck ", "hypothesis"
    )
    assert payload == {
        "subject": "emotions",
        "observation": "[hypothesis] tired",
        "measure": "8/10",
        "doubt": "why",
        "struggle": "stuck",
    }
    empty = web.build_reflection("", "x", "", "", "", "hypothesis")
    assert empty["subject"] == "general"
    assert empty["measure"] is None


def test_do_reflect_runs_without_a_browser(web, monkeypatch):
    for name in (
        "observation_input", "subject_input", "measure_input",
        "doubt_input", "struggle_input",
    ):
        setattr(web, name, _FakeElement())
    web.observation_input.value = "a new thought"
    web.subject_input.value = "emotions"
    web.struggle_input.value = "still stuck"
    for name in (
        "reflect_btn", "form_msg", "map_msg", "readiness_msg", "related_input",
        "prior_container", "prior_summary",
    ):
        setattr(web, name, _FakeElement())

    events = []

    async def noop():
        events.append("reloaded")

    monkeypatch.setattr(
        web, "set_msg", lambda el, text, kind="": events.append((text, kind))
    )
    monkeypatch.setattr(web, "load_entries", noop)
    monkeypatch.setattr(web, "load_related", noop)

    asyncio.run(web.do_reflect())

    assert web.mind.calls == [{
        "subject": "emotions",
        "observation": "[hypothesis] a new thought",
        "measure": None,
        "doubt": None,
        "struggle": "still stuck",
    }]
    assert web.observation_input.value == ""
    assert web.struggle_input.value == ""
    assert ("Logged reflection #1.", "ok") in events


def test_critique_css_targets_the_label_itself():
    source = APP.read_text()
    rule = source.split(".critique-box {", 1)[1].split("}", 1)[0]
    assert "white-space: pre-wrap;" in rule
    assert ".critique-box pre" not in source


def test_no_encryption_misclaim():
    source = APP.read_text()
    assert "encrypted on your disk" not in source
    assert "stored unencrypted" in source
    assert "owner-only permissions (0o600)" in source.lower()


# --- Controls must be functional, not decorative -----------------------------

def test_no_decorative_side_cards(web):
    """The old Cold Mode / Prior entry side cards had no handlers; forbid them."""
    source = APP.read_text()
    for label in ('"❄️", "Cold Mode"', '"↩️", "Prior entry"', '"🦙", "Local LLM"'):
        assert label not in source


def test_set_heat_and_tags_use_nicegui4_classes_api(web):
    """NiceGUI 4 classes(add=..., remove=...) take strings, not a positional + bool.

    The browser once froze Log Reflection at \"Logging…\" because set_msg passed
    both a positional class and add=; the strict fake above now rejects that.
    """
    chips = []
    for val in range(4):
        chip = _FakeElement()
        chip.props = {"data-val": str(val)}
        chips.append(chip)
    web.heat_chips = chips

    web.set_heat(3)  # would raise TypeError with the old buggy call
    assert web.HEAT_LEVEL == 3

    web.set_tag("subjective truth")
    assert web.EPISTEMIC_TAG == "subjective truth"
    web.set_tag("hypothesis")
    web.set_heat(2)  # restore module state for other tests


def test_cold_mode_suppresses_the_llm_call(web, monkeypatch):
    for name in ("critique_obs", "critique_subj", "critique_btn", "critique_out"):
        setattr(web, name, _FakeElement())
    web.critique_obs.value = "a thought"
    web.critique_subj.value = "emotions"
    web.set_cold_mode(True)

    called = []
    monkeypatch.setattr(web, "critique", lambda *a, **k: called.append(1) or "LLM REPLY")

    asyncio.run(web.do_critique())

    assert called == [], "Cold Mode must make zero critique() calls"
    assert "no language-model call" in web.critique_out.text.lower()
    web.set_cold_mode(False)


def test_prior_entry_is_read_only_dict_context(web, monkeypatch):
    web.subject_input = _FakeElement("emotions")
    web.prior_container = _FakeElement()
    web.prior_summary = _FakeElement()
    web.mind.last = {
        "when": "2026-01-01", "subject": "emotions",
        "observation": "[Hypothesis] felt heavy", "measure": "8/10",
        "doubt": "is it real", "struggle": "", "resolved": 0,
    }

    class _FakeUI:
        """Minimal NiceGUI stand-in supporting `with ui.column()/element()`."""

        def label(self, *args, **kwargs):
            return _FakeElement(args[0] if args else "")

        def column(self, *args, **kwargs):
            return _FakeElement()

        def element(self, *args, **kwargs):
            return _FakeElement()

    monkeypatch.setattr(web, "ui", _FakeUI())

    asyncio.run(web.load_prior_entry())

    # The prior entry is a dict from get_last_entry, shown in a read-only panel.
    # It is never written into an editable field such as struggle_input.
    assert "felt heavy" not in getattr(web, "struggle_input", _FakeElement()).value
    assert "evolved" in web.prior_summary.text
    assert web.mind.last["observation"] == "[Hypothesis] felt heavy"


def test_knot_renders_one_curve_per_entry_and_is_honest():
    """The SVG encodes only a count, and says so; empty context renders nothing."""
    source = APP.read_text()
    assert "past reflections retrieved" in source
    assert "ui.html(" in source  # not a ui.label, which would escape the markup
    assert "def render_count_svg" in source
    assert '<svg' in source

    import importlib.util
    spec = importlib.util.spec_from_file_location("web_for_svg", str(APP))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.render_count_svg(0) == ""
    for n in (1, 3, 5):
        svg = mod.render_count_svg(n)
        assert svg.count("<path") == n
        assert f"{n} past reflections retrieved" in svg
