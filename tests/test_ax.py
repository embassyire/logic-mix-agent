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
        v = el.a.get(name)
        return v() if callable(v) else v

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



# ---------------------------------------------------------------- Logic 13 table layout

@pytest.fixture
def table_logic():
    """Mirrors the real RDeEsser Controls view dump: rows of name / display group / slider."""
    def row(name, mn, mx, raw, fmt, editable=True):
        slider = El("AXSlider", value=float(raw), mn=float(mn), mx=float(mx))
        inner = El("AXSlider", value=lambda: slider.a["AXValue"])
        disp = El("AXGroup", value=lambda: fmt(slider.a["AXValue"]), children=[inner])
        kids = [El("AXStaticText", value=name + ":"), disp] + ([slider] if editable else [])
        return El("AXRow", children=[El("AXCell", children=kids)]), slider

    # internal 0..10000 scales, like Logic's (non-linear, unknown to the code)
    thr_fmt = lambda r: f"{-60 + 60 * (r / 10000) ** 0.8:.1f} dB"
    freq_fmt = lambda r: f"{round(2000 * 8 ** (r / 10000))} Hz"
    types = ["LowPass", "BandPass", "HighShelf"]
    type_fmt = lambda r: types[int(round(r))]
    rows = [
        row("Freq", 0, 10000, 8450, freq_fmt),
        row("FilterType", 0, 2, 1, type_fmt),
        row("Threshold", 0, 10000, 6693, thr_fmt),
        row("Out VU Left", 0, 1, 0, lambda r: f"{r:.3f}", editable=False),
    ]
    table = El("AXTable", children=[r for r, _ in rows] + [El("AXColumn")])
    win = El("AXWindow", title="-LEADS BUSS-", children=[
        El("AXButton", desc="close", actions=["AXPress"]),
        El("AXMenuButton", title="Controls", desc="view", actions=["AXShowMenu"]),
        El("AXPopUpButton", value="Untitled", actions=["AXPress", "AXCancel"]),
        El("AXStaticText", value="RDeEsser (s)"),
        El("AXScrollArea", children=[table]),
        El("AXStaticText", value="-LEADS BUSS-"),
    ])
    ax.set_backend_factory(lambda: FakeAX([win]))
    ax.time.sleep = lambda s: None
    yield {r_name: s for (r_name, (_, s)) in zip(["Freq", "FilterType", "Threshold", "VU"], rows)}
    ax.set_backend_factory(None)
    import time as _t
    ax.time.sleep = _t.sleep


def test_table_lists_params_with_display(table_logic):
    r = ax.plugin_controls("leads")
    by = {p["name"]: p for p in r["parameters"]}
    assert r["plugin"] == "RDeEsser (s)"
    assert by["Threshold"]["editable"] and by["Threshold"]["display"].endswith("dB")
    assert by["Out VU Left"]["editable"] is False
    assert ax.controls_view("leads")["changed"] is False


def test_table_set_db_by_display_search(table_logic):
    r = ax.set_value("leads", "threshold", "-30 dB")
    assert abs(ax.parse_display(r["after"]) - (-30)) <= 0.1
    assert r["before"] != r["after"]


def test_table_set_khz_and_option(table_logic):
    r = ax.set_value("leads", "Freq", "8 kHz")
    assert abs(ax.parse_display(r["after"]) - 8000) <= 20
    r = ax.set_value("leads", "FilterType", "HighShelf")
    assert r["after"] == "HighShelf"
    with pytest.raises(ax.AXError, match="no option"):
        ax.set_value("leads", "FilterType", "Notch")


def test_table_nudge_and_readonly(table_logic):
    before = ax.parse_display(ax.plugin_controls("leads", "thresh")["parameters"][0]["display"])
    r = ax.nudge("leads", "Threshold", -4)
    assert abs(ax.parse_display(r["after"]) - (before - 4)) <= 0.1
    with pytest.raises(ax.AXError, match="read-only"):
        ax.set_value("leads", "Out VU Left", "0.5")
    with pytest.raises(ax.AXError, match="Parameters:"):
        ax.set_value("leads", "Ratio", "3")


def test_parse_display():
    assert ax.parse_display("-26.5 dB") == -26.5
    assert ax.parse_display("11.6 kHz") == 11600
    assert ax.parse_display("11592 Hz") == 11592
    assert ax.parse_display("-inf dB") == -1e9
    assert ax.parse_display("BandPass") is None


def test_numeric_set_never_jumps_to_extremes(table_logic):
    slider = table_logic["Threshold"]
    seen = []
    orig = ax._set_raw

    def spy(axb, prm, raw):
        if prm.name == "Threshold":
            seen.append(raw)
        return orig(axb, prm, raw)

    ax._set_raw = spy
    try:
        r = ax.set_value("leads", "Threshold", "-24 dB")
    finally:
        ax._set_raw = orig
    assert abs(ax.parse_display(r["after"]) - (-24)) <= 0.1
    assert min(seen) > 1000 and max(seen) < 9900  # stayed near the current/target region
    assert len(seen) < 15


def test_two_plugin_windows_on_same_track(table_logic):
    f6 = El("AXWindow", title="-LEADS BUSS-", children=[El("AXStaticText", value="F6 (s)")])
    rd = ax.backend().attr(ax.backend().root(), "AXWindows")[0]
    ax.set_backend_factory(lambda: FakeAX([rd, f6]))
    with pytest.raises(ax.AXError, match="track / plugin"):
        ax.plugin_controls("-LEADS BUSS-")
    assert ax.plugin_controls("-LEADS BUSS- / RDeEsser")["plugin"] == "RDeEsser (s)"
    assert ax.window_by(ax.backend(), "F6").title == "-LEADS BUSS-"
    assert ax.window_by(ax.backend(), "-LEADS BUSS- / F6") is not None


# ---------------------------------------------------------------- transport + menus

def test_transport_presses_control_bar_buttons(monkeypatch):
    pressed = []
    play = El("AXCheckBox", desc="Play", value=0, actions=["AXPress"],
              on_press=lambda e: (pressed.append("play"), e.a.update(AXValue=1)))
    stop = El("AXButton", desc="Stop", actions=["AXPress"], on_press=lambda e: pressed.append("stop"))
    cyc = El("AXCheckBox", desc="Cycle", value=0, actions=["AXPress"],
             on_press=lambda e: e.a.update(AXValue=1 - e.a["AXValue"]))
    main = El("AXWindow", title="25thWedNov2026 - Tracks",
              children=[El("AXGroup", desc="Control Bar", children=[play, stop, cyc])])
    main.a["AXSubrole"] = "AXStandardWindow"
    plug = El("AXWindow", title="-LEADS BUSS-")
    plug.a["AXSubrole"] = "AXDialog"
    ax.set_backend_factory(lambda: FakeAX([plug, main]))
    monkeypatch.setattr(ax.time, "sleep", lambda s: None)
    try:
        assert ax.transport("play")["state"] == 1.0
        ax.transport("stop")
        assert ax.transport("cycle")["state"] == 1.0
        assert pressed == ["play", "stop"]
        with pytest.raises(ax.AXError, match="Buttons seen"):
            ax.transport("go_to_start")
    finally:
        ax.set_backend_factory(None)


def test_menu_select_walks_submenus_to_insert_plugin(monkeypatch):
    inserted = []

    def submenu(owner_item, names, leaf_cb):
        def open_(_e):
            owner_item.kids[:] = [El("AXMenu", children=[
                El("AXMenuItem", title=n, actions=["AXPress"],
                   on_press=(lambda n: lambda _x: leaf_cb(n))(n)) for n in names])]
        return open_

    dyn = El("AXMenuItem", title="Dynamics", actions=["AXPress"])
    ng = El("AXMenuItem", title="Noise Gate", actions=["AXPress"])
    ng.on_press = submenu(ng, ["Mono", "Stereo"], lambda n: inserted.append(f"Noise Gate {n}"))
    dyn.on_press = lambda _e: dyn.kids.__setitem__(slice(None), [El("AXMenu", children=[
        El("AXMenuItem", title="Compressor", actions=["AXPress"]), ng])])
    slot = El("AXButton", desc="insert", actions=["AXShowMenu"])
    root_menu = El("AXMenu", children=[El("AXMenuItem", title="EQ", actions=["AXPress"]), dyn])

    class SlotAX(FakeAX):
        def action(self, el, name):
            if el is slot and name == "AXShowMenu":
                slot.kids[:] = [root_menu]
                return True
            return super().action(el, name)

    main = El("AXWindow", title="Mixer", children=[El("AXGroup", children=[slot])])
    ax.set_backend_factory(lambda: SlotAX([main]))
    monkeypatch.setattr(ax.time, "sleep", lambda s: None)
    try:
        r = ax.menu_select("w0/0/0", ["Dynamics", "Noise Gate", "Mono"])
        assert r["chose"] == ["Dynamics", "Noise Gate", "Mono"] and inserted == ["Noise Gate Mono"]
        slot.kids[:] = []
        with pytest.raises(ax.AXError, match="Items there"):
            ax.menu_select("w0/0/0", ["Dynamics", "Expander"])
    finally:
        ax.set_backend_factory(None)


def test_strip_context_finds_deep_strip(logic):
    lines = ax.strip_context("Tracks", "-BGV BUSS-")
    assert any("F6 Stereo" in l for l in lines) and any("actions=Press" in l for l in lines)
    assert "Nothing mentioning" in ax.strip_context("Tracks", "NOPE")[0]


def _tracklist_window():
    def header(i, name, focus=0):
        f = El("AXRadioButton", desc="Has Focus", value=focus, actions=["AXPress"])
        f.on_press = lambda e: e.a.update(AXValue=1)
        return El("AXLayoutItem", desc=f"Track {i} \u201c{name}\u201d", actions=["AXShowMenu"], children=[
            f, El("AXCheckBox", desc="Mute", value=0, actions=["AXPress"]),
            El("AXButton", desc=f"Track {i} \u201c{name}\u201d", value=0, actions=["AXPress"]),
            El("AXTextField", desc=name, value=0, actions=["AXPress"])])
    hdr = El("AXGroup", desc="Tracks header", children=[
        header(32, "Main Keys L", 1), header(103, "MIX BUSS (no playback)"),
        header(104, "MASTER/LIMIT BUSS (Music+Vox+PlayBack)")])
    inspector = El("AXGroup", desc="Inspector", children=[
        El("AXStaticText", value="MASTER/LIMIT BUSS (Music+Vox+PlayBack)"),
        El("AXButton", desc="L2 Stereo", actions=["AXPress"])])
    main = El("AXWindow", title="25thWedNov2026 - Tracks",
              children=[El("AXScrollArea", children=[hdr]), inspector])
    main.a["AXSubrole"] = "AXStandardWindow"
    return main


def test_select_track_and_strip_skips_tracklist(monkeypatch):
    main = _tracklist_window()
    ax.set_backend_factory(lambda: FakeAX([main]))
    monkeypatch.setattr(ax.time, "sleep", lambda s: None)
    try:
        r = ax.select_track("MASTER/LIMIT BUSS")
        assert r["track"].startswith("MASTER/LIMIT BUSS") and r["has_focus"] == 1.0
        lines = ax.strip_context("Tracks", "MASTER")
        assert any("L2 Stereo" in l for l in lines)
        assert not any("Tracks header" in l for l in lines)
        assert "only in the track list" in ax.strip_context("Tracks", "Main Keys L")[0]
        with pytest.raises(ax.AXError, match="several tracks"):
            ax.select_track("BUSS")
    finally:
        ax.set_backend_factory(None)


# ---------------------------------------------------------------- Mixer strips (real Logic 13 layout)

def _strip(name, n_plugins, n_empty, y0=100, on_open=None):
    kids = [El("AXTextField", desc="name", value=name),
            El("AXButton", desc="mute", value="off", actions=["AXPress"]),
            El("AXSlider", desc="volume fader", value=150.0)]
    y = y0
    for _ in range(n_empty):  # Logic lists empty slots first in AX order
        b = El("AXButton", desc="audio plug-in", actions=["AXPress", "AXShowMenu"])
        b.a["AXPosition"] = f"<AXValue> {{value = x:10.000000 y:{y + 500:.6f} type = kAXValueCGPointType}}"
        kids.append(b)
        y += 20
    for i in range(n_plugins):
        opn = El("AXButton", desc="open", actions=["AXPress"],
                 on_press=(lambda i: lambda e: on_open and on_open(name, i))(i))
        g = El("AXGroup", desc="audio plug-in", children=[
            El("AXCheckBox", desc="bypass", value="True", actions=["AXPress"]), opn,
            El("AXButton", desc="list", actions=["AXPress"])])
        g.a["AXPosition"] = f"<AXValue> {{value = x:10.000000 y:{y0 + 20 * i:.6f} type = kAXValueCGPointType}}"
        kids.append(g)
    return El("AXLayoutItem", desc="92 26 4", actions=["AXShowMenu"], children=kids)


def test_mixer_strips_open_scroll_and_insert(monkeypatch):
    opened_wins = []
    plugin_names = {"MASTER/LIMIT BUSS (Music+Vox+PlayBack)": ["L2 (s)", "PuigTec EQP1A (s)"]}

    def on_open(track, i):
        w = El("AXWindow", title=track, children=[El("AXStaticText", value=plugin_names[track][i])])
        w.a["AXSubrole"] = "AXDialog"
        wins.insert(0, w)
        opened_wins.append(track)

    visible = [_strip("Electric Gtr 2", 3, 5), _strip("Alto 1", 3, 5)]
    offscreen = [_strip("MIX BUSS (no playback)", 1, 7),
                 _strip("MASTER/LIMIT BUSS (Music+Vox+PlayBack)", 2, 6, on_open=on_open)]
    area = El("AXLayoutArea", desc="Mixer", children=list(visible))
    scroll = El("AXScrollArea", actions=["AXScrollRightByPage", "AXScrollLeftByPage"], children=[area])
    inspector = El("AXLayoutArea", desc="Mixer", children=[_strip("OVH R", 0, 1), _strip("-OVH BUSS-", 0, 1)])
    main = El("AXWindow", title="25thWedNov2026 - Tracks",
              children=[El("AXGroup", children=[inspector]), El("AXGroup", children=[scroll])])
    main.a["AXSubrole"] = "AXStandardWindow"
    wins = [main]

    class MixAX(FakeAX):
        def action(self, el, name):
            if el is scroll and name == "AXScrollRightByPage":
                area.kids[:] = offscreen
                return True
            if name == "AXScrollRightByPage":
                return False
            return super().action(el, name)

    ax.set_backend_factory(lambda: MixAX(wins))
    monkeypatch.setattr(ax.time, "sleep", lambda s: None)
    try:
        ms = ax.mixer_strips()
        assert [s["name"] for s in ms if s["where"] == "mixer"] == ["Electric Gtr 2", "Alto 1"]
        assert [s["name"] for s in ms if s["where"] == "inspector"] == ["OVH R", "-OVH BUSS-"]
        r = ax.strip_plugins("MASTER/LIMIT BUSS")
        assert r["plugins"] == 2 and r["empty_slots"] == 6
        assert r["opened_windows"] == ["MASTER/LIMIT BUSS (Music+Vox+PlayBack) / L2",
                                       "MASTER/LIMIT BUSS (Music+Vox+PlayBack) / PuigTec EQP1A"]
        # insert picks the empty slot just below the existing plug-ins (smallest y below them)
        chosen = {}
        monkeypatch.setattr(ax, "menu_select", lambda path, items: chosen.update(path=path) or {"chose": items})
        out = ax.insert_plugin("MIX BUSS", ["Dynamics", "Compressor", "Stereo"])
        assert out["chose"] == ["Dynamics", "Compressor", "Stereo"]
        strip = ax.resolve(ax.backend(), chosen["path"].rsplit("/", 1)[0])
        slot_el = ax.resolve(ax.backend(), chosen["path"]).el
        assert slot_el.a["AXRole"] == "AXButton" and "y:600" in slot_el.a["AXPosition"]
        with pytest.raises(ax.AXError, match="No Mixer strip"):
            ax.strip_plugins("Banjo")
    finally:
        ax.set_backend_factory(None)
