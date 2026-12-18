"""Tests for the no-linking plugin control, against a fake Logic UI tree."""

import pytest

from logic_mix_agent import ax


class El:
    def __init__(self, role, title=None, desc=None, value=None, children=None, mn=None, mx=None,
                 actions=None, accepts_set=True, step=None, on_press=None):
        self.a = {"AXRole": role, "AXTitle": title, "AXDescription": desc, "AXValue": value,
                  "AXMinValue": mn, "AXMaxValue": mx}
        self.kids = children or []
        self.acts = actions or []
        self.accepts_set = accepts_set
        self.step = step
        self.on_press = on_press


class FakeAX:
    def __init__(self, wins):
        self.app = El("AXApplication")
        self.app.a["AXWindows"] = wins

    def root(self):
        return self.app

    def attr(self, el, name):
        if name == "AXChildren":
            return el.kids
        return el.a.get(name)

    def set(self, el, name, value):
        if not el.accepts_set:
            return False
        mn, mx = el.a.get("AXMinValue"), el.a.get("AXMaxValue")
        if isinstance(value, float) and mn is not None:
            value = min(max(value, mn), mx)
        el.a[name] = value
        return True

    def action(self, el, name):
        if name not in el.acts:
            return False
        if name == "AXPress" and el.on_press:
            el.on_press(el)
        if name in ("AXIncrement", "AXDecrement"):
            v = el.a["AXValue"] + (el.step if name == "AXIncrement" else -el.step)
            el.a["AXValue"] = min(max(v, el.a["AXMinValue"]), el.a["AXMaxValue"])
        return True

    def actions(self, el):
        return el.acts


def popup(value, options, on_choose):
    p = El("AXPopUpButton", value=value, actions=["AXPress", "AXCancel"])

    def open_menu(el):
        items = []
        for o in options:
            it = El("AXMenuItem", title=o, actions=["AXPress"])
            it.on_press = (lambda o: lambda _e: (on_choose(o), el.kids.clear()))(o)
            items.append(it)
        el.kids[:] = [El("AXMenu", children=items)]

    p.on_press = open_menu
    return p


@pytest.fixture
def logic():
    """Mirrors a real Logic 13 plugin window dump (RDeEsser on -LEADS BUSS-), plus a Mixer."""
    state = {"view": "Editor", "preset": "Untitled"}
    params = El("AXGroup", children=[
        El("AXStaticText", value="Threshold"),
        El("AXSlider", value=-20.0, mn=-60.0, mx=0.0, actions=["AXIncrement", "AXDecrement"]),
        El("AXStaticText", value="-20.0 dB"),
        El("AXSlider", desc="Frequency", value=6000.0, mn=2000.0, mx=16000.0, accepts_set=False,
           actions=["AXIncrement", "AXDecrement"], step=100.0),
        El("AXCheckBox", title="Sidechain", value=0, actions=["AXPress"]),
        El("AXPopUpButton", desc="Mode", value="Split", actions=["AXPress"]),
    ])

    def make_menu(owner, options, on_choose):
        def open_menu(el):
            items = []
            for o in options:
                it = El("AXMenuItem", title=o, actions=["AXPress"])
                it.on_press = (lambda o: lambda _e: (on_choose(o), owner.kids.clear()))(o)
                items.append(it)
            owner.kids[:] = [El("AXMenu", children=items)]
        return open_menu

    win = El("AXWindow", title="-LEADS BUSS-")

    def choose_view(v):
        state["view"] = v
        view_btn.a["AXTitle"] = v
        body = [params] if v == "Controls" else []
        win.kids[:] = header + body

    def choose_preset(p):
        state["preset"] = p
        preset.a["AXValue"] = p

    view_btn = El("AXMenuButton", title="Editor", desc="view", actions=["AXShowMenu"])
    view_btn.on_press = None
    view_btn.acts = ["AXShowMenu"]
    preset = El("AXPopUpButton", value="Untitled", actions=["AXPress", "AXCancel"])
    preset.on_press = make_menu(preset, ["Setting", "Undo", "Load…", "Save", "AU Presets",
                                         "Pres 0: Renaissance DeEsser Full Reset",
                                         "Pres17: Hi Hat Leakage Reducer"], choose_preset)
    header = [
        El("AXButton", desc="close", actions=["AXPress"]),
        El("AXCheckBox", title="Button", desc="link", value=0, actions=["AXPress"]),
        view_btn,
        El("AXStaticText", value="View:"),
        El("AXCheckBox", title=" ", desc="bypass", value=1, actions=["AXPress"]),
        El("AXCheckBox", title="Compare", desc="compare", value=1, actions=["AXPress"]),
        preset,
        El("AXStaticText", value="RDeEsser (s)"),
        El("AXStaticText", value="-LEADS BUSS-"),
    ]
    win.kids[:] = list(header)
    show = make_menu(view_btn, ["Editor", "Controls"], choose_view)

    class ShowMenuAX(FakeAX):
        def action(self, el, name):
            if name == "AXShowMenu" and el is view_btn:
                show(el)
                return True
            return super().action(el, name)

    opened = {"n": 0}

    def open_win(_el):
        opened["n"] += 1
        wins.append(El("AXWindow", title="-BGV BUSS-"))

    strip = El("AXGroup", children=[
        El("AXStaticText", value="-BGV BUSS-"),
        El("AXButton", desc="F6 Stereo", actions=["AXPress"], on_press=open_win),
    ])
    mixer = El("AXWindow", title="25thWedNov2026 - Tracks", children=[El("AXGroup", children=[strip])])
    wins = [win, mixer]
    ax.set_backend_factory(lambda: ShowMenuAX(wins))
    yield {"state": state, "params": params, "opened": opened, "wins": wins}
    ax.set_backend_factory(None)


def test_windows_list_shows_plugin(logic):
    w = ax.list_windows()
    assert w[0]["title"] == "-LEADS BUSS-" and w[0]["plugin"] == "RDeEsser (s)"


def test_editor_view_needs_switch_then_controls_listed(logic):
    r = ax.plugin_controls("leads")
    assert all(c["label"] not in ("Threshold",) for c in r["controls"])
    assert not any(c["label"] == "View:" for c in r["controls"])  # preset menu isn't "View:"
    assert ax.controls_view("-LEADS BUSS-")["changed"] is True
    r = ax.plugin_controls("leads")
    labels = {c["label"]: c for c in r["controls"]}
    assert labels["Threshold"]["value"] == -20.0 and labels["Threshold"]["display"] == "-20.0 dB"
    assert labels["Threshold"]["range"] == [-60.0, 0.0]
    assert {"Frequency", "Sidechain", "Mode"} <= set(labels)
    assert ax.controls_view("leads")["changed"] is False


def test_window_found_by_plugin_name(logic):
    ax.controls_view("rdeesser")
    assert ax.plugin_controls("RDeEsser")["window"] == "-LEADS BUSS-"


def test_set_slider_direct_and_readback(logic):
    ax.controls_view("leads")
    r = ax.set_value("leads", "threshold", "-32")
    assert r["before"]["value"] == -20.0 and r["after"]["value"] == -32.0


def test_set_slider_via_stepping_when_direct_write_refused(logic):
    ax.controls_view("leads")
    r = ax.set_value("leads", "Frequency", 7400)
    assert r["after"]["value"] == pytest.approx(7400, abs=100)


def test_checkbox_and_ambiguity_and_missing(logic):
    ax.controls_view("leads")
    assert ax.set_value("leads", "Sidechain", "on")["after"]["label"] == "Sidechain"
    with pytest.raises(ax.AXError, match="No control named"):
        ax.set_value("leads", "Ratio", 3)


def test_unknown_window_lists_open_ones(logic):
    with pytest.raises(ax.AXError, match="Open windows"):
        ax.plugin_controls("Organ")


def test_open_plugin_from_mixer(logic):
    r = ax.open_plugin("-BGV BUSS-", "F6")
    assert r["new_windows"] == ["-BGV BUSS-"] and logic["opened"]["n"] == 1
    with pytest.raises(ax.AXError, match="Couldn't find"):
        ax.open_plugin("-SAX BUSS-", "F6")


def test_find_and_press_and_dump(logic):
    hits = ax.find("F6", roles=["AXButton"])
    assert hits and hits[0]["window"].endswith("Tracks")
    ax.press(hits[0]["path"])
    assert logic["opened"]["n"] == 1
    lines = ax.dump("leads", text_filter="menubutton")
    assert any('title="Editor"' in l for l in lines)


def test_stale_path_message(logic):
    with pytest.raises(ax.AXError, match="no longer exists"):
        ax.press("w9/0")


def test_presets_list_and_load(logic):
    r = ax.presets("leads")
    assert r["plugin"] == "RDeEsser (s)" and r["current"] == "Untitled"
    assert "Pres17: Hi Hat Leakage Reducer" in r["presets"] and "Save" not in r["presets"]
    out = ax.load_preset("leads", "hi hat leakage")
    assert out["after"] == "Pres17: Hi Hat Leakage Reducer" and logic["state"]["preset"] == out["after"]
    with pytest.raises(ax.AXError, match="No preset matching"):
        ax.load_preset("leads", "Banana")
