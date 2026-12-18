"""Operate Logic Pro's plugin windows through macOS Accessibility. No MIDI linking.

Every plugin, Waves included, has a generic "Controls" view in Logic (plain
sliders, menus and checkboxes with parameter names). Those are visible to macOS
Accessibility, the same permission Terminal already has for the Logic tool
server. This module finds a plugin window, switches it to Controls view, reads
every parameter with its current value, and sets a parameter by name, then reads
it back to confirm.

Element paths look like "w2/0/3/1": window index, then child indices. They are
only valid until the window's layout changes, so re-find before reusing.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Iterator

LOGIC_BUNDLE_IDS = ("com.apple.logic10", "com.apple.mobilelogic")
ADJUSTABLE = {"AXSlider", "AXIncrementor", "AXTextField", "AXPopUpButton", "AXCheckBox",
              "AXValueIndicator", "AXComboBox", "AXRadioButton"}
TEXT_ROLES = {"AXStaticText", "AXTextField"}


class AXError(RuntimeError):
    pass


# ---------------------------------------------------------------- backends

class MacAX:
    """Real backend (pyobjc). Only imported on macOS."""

    def __init__(self, pid: int):
        import ApplicationServices as AS

        self.AS = AS
        self.app = AS.AXUIElementCreateApplication(pid)
        AS.AXUIElementSetMessagingTimeout(self.app, 3.0)
        # Don't trust AXIsProcessTrusted alone: try a real read. If macOS blocks it,
        # ask macOS to show its permission prompt, which adds the right entry.
        err, _ = AS.AXUIElementCopyAttributeValue(self.app, "AXWindows", None)
        if err == -25211:  # kAXErrorAPIDisabled: no Accessibility permission
            try:
                AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True})
            except Exception:
                pass
            import os
            import sys

            py = os.path.realpath(sys.executable)
            raise AXError(
                "macOS is blocking Accessibility for this tool. A system prompt should have "
                "appeared: click Open System Settings and switch on the new entry (it may be "
                "called Python or python3.12). If no prompt appeared: System Settings → Privacy "
                f"& Security → Accessibility → + → press Cmd-Shift-G, paste {py} , add it and "
                "switch it on. Then quit and reopen Terminal and try again."
            )

    def root(self):
        return self.app

    def attr(self, el, name):
        err, v = self.AS.AXUIElementCopyAttributeValue(el, name, None)
        return v if err == 0 else None

    def set(self, el, name, value) -> bool:
        return self.AS.AXUIElementSetAttributeValue(el, name, value) == 0

    def action(self, el, name) -> bool:
        return self.AS.AXUIElementPerformAction(el, name) == 0

    def actions(self, el) -> list[str]:
        err, names = self.AS.AXUIElementCopyActionNames(el, None)
        return list(names or []) if err == 0 else []


def find_logic_pid() -> int:
    try:
        from AppKit import NSWorkspace
    except ImportError as e:
        raise AXError("Plugin control needs macOS (pyobjc not available).") from e
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.bundleIdentifier() in LOGIC_BUNDLE_IDS or (app.localizedName() or "").startswith("Logic Pro"):
            return int(app.processIdentifier())
    raise AXError("Logic Pro is not running.")


_backend_factory = None


def set_backend_factory(factory):
    """Tests install a fake backend here."""
    global _backend_factory
    _backend_factory = factory


def backend():
    if _backend_factory:
        return _backend_factory()
    return MacAX(find_logic_pid())


# ---------------------------------------------------------------- tree helpers

def _s(v) -> str | None:
    if v is None:
        return None
    try:
        return str(v)
    except Exception:
        return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@dataclass
class Node:
    el: Any
    path: str
    role: str | None
    title: str | None
    desc: str | None
    value: Any
    parent: "Node | None" = None
    index: int = 0


def _node(ax, el, path, parent=None, index=0) -> Node:
    return Node(el, path, _s(ax.attr(el, "AXRole")), _s(ax.attr(el, "AXTitle")),
                _s(ax.attr(el, "AXDescription")), ax.attr(el, "AXValue"), parent, index)


def windows(ax) -> list[Node]:
    wins = ax.attr(ax.root(), "AXWindows") or []
    return [_node(ax, w, f"w{i}", None, i) for i, w in enumerate(wins)]


def children(ax, n: Node) -> list[Node]:
    kids = ax.attr(n.el, "AXChildren") or []
    return [_node(ax, k, f"{n.path}/{i}", n, i) for i, k in enumerate(kids)]


def walk(ax, start: Node, max_depth=12, max_nodes=4000) -> Iterator[Node]:
    stack, seen = [(start, 0)], 0
    while stack and seen < max_nodes:
        n, d = stack.pop()
        yield n
        seen += 1
        if d < max_depth:
            stack.extend((c, d + 1) for c in reversed(children(ax, n)))


def resolve(ax, path: str) -> Node:
    parts = path.split("/")
    wins = windows(ax)
    try:
        n = wins[int(parts[0].lstrip("w"))]
        for p in parts[1:]:
            n = children(ax, n)[int(p)]
    except (IndexError, ValueError) as e:
        raise AXError(f"Element {path} no longer exists (the window changed). Find it again.") from e
    return n


def window_by(ax, match: str | int | None) -> Node:
    wins = windows(ax)
    if not wins:
        raise AXError("Logic has no open windows.")
    if isinstance(match, int) or (isinstance(match, str) and match.isdigit()):
        i = int(match)
        if 0 <= i < len(wins):
            return wins[i]
        raise AXError(f"No window {i}. Open windows: {[w.title for w in wins]}")
    if match and " / " in match:  # "track / plugin" when a track has several plugin windows open
        tpart, ppart = (s.strip().lower() for s in match.split(" / ", 1))
        hits = [w for w in wins if tpart in (w.title or "").lower()
                and ppart in (_plugin_name(ax, w) or "").lower()]
        if len(hits) == 1:
            return hits[0]
        raise AXError(f"No single window matches '{match}'. Open: {_window_labels(ax, wins)}")
    if match:
        m = match.lower()
        hits = [w for w in wins if m in (w.title or "").lower()]
        if len(hits) > 1:  # same track, several plugins: try the plugin name too
            by_plugin = [w for w in hits if m in (_plugin_name(ax, w) or "").lower()]
            if len(by_plugin) == 1:
                return by_plugin[0]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise AXError(
                f"Several windows match '{match}': {_window_labels(ax, hits)}. "
                f"Use 'track / plugin', e.g. '{hits[0].title} / {(_plugin_name(ax, hits[0]) or 'plugin').split(' (')[0]}'."
            )
        # plugin windows carry the plugin name as header text, e.g. "RDeEsser (s)"
        hits = [w for w in wins if m in (_plugin_name(ax, w) or "").lower()]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise AXError(f"Several windows have '{match}': {[w.title for w in hits]}. Use the track name.")
        raise AXError(f"No open window matches '{match}'. Open windows: {_window_labels(ax, wins)}")
    raise AXError("Say which window (title text or index).")


def label_of(ax, n: Node) -> str | None:
    for cand in (n.title, n.desc, _s(ax.attr(n.el, "AXHelp"))):
        if cand and cand.strip():
            return cand.strip()
    # nearest text sibling before it (Logic's Controls view puts the name left of the control)
    if n.parent is not None:
        sibs = children(ax, n.parent)
        if n.index > 0:
            s = sibs[n.index - 1]
            if s.role == "AXStaticText":
                t = _s(s.value) or s.title
                if t and t.strip() and not _looks_numeric(t):
                    return t.strip()
    return None


def _looks_numeric(t: str) -> bool:
    t = t.strip().replace("dB", "").replace("Hz", "").replace("kHz", "").replace("ms", "").replace("%", "").strip()
    try:
        float(t.replace(",", "."))
        return True
    except ValueError:
        return t in {"-inf", "+inf", "off", "Off", "On", "on"}


def display_of(ax, n: Node) -> str | None:
    for name in ("AXValueDescription",):
        v = _s(ax.attr(n.el, name))
        if v:
            return v
    if n.parent is not None:  # value text right after the control
        sibs = children(ax, n.parent)
        for s in sibs[n.index + 1: n.index + 3]:
            if s.role in TEXT_ROLES:
                t = _s(s.value) or s.title
                if t and _looks_numeric(t):
                    return t.strip()
    return None


def describe(ax, n: Node) -> dict[str, Any]:
    out = {"path": n.path, "role": n.role, "label": label_of(ax, n)}
    v = n.value
    out["value"] = _num(v) if _num(v) is not None else _s(v)
    mn, mx = _num(ax.attr(n.el, "AXMinValue")), _num(ax.attr(n.el, "AXMaxValue"))
    if mn is not None or mx is not None:
        out["range"] = [mn, mx]
    d = display_of(ax, n)
    if d:
        out["display"] = d
    return out


# ---------------------------------------------------------------- high level

def _plugin_name(ax, w: Node) -> str | None:
    for n in children(ax, w):
        if n.role == "AXStaticText":
            t = _s(n.value) or ""
            if t and t != w.title and not t.endswith(":"):
                return t
    return None


def _window_labels(ax, wins) -> list[str]:
    out = []
    for w in wins:
        pl = _plugin_name(ax, w)
        out.append(f"{w.title} / {pl.split(' (')[0]}" if pl else (w.title or "?"))
    return out


def list_windows() -> list[dict]:
    ax = backend()
    out = []
    for w in windows(ax):
        out.append({"index": w.index, "title": w.title, "subrole": _s(ax.attr(w.el, "AXSubrole")),
                    "plugin": _plugin_name(ax, w)})
    return out


def dump(window: str | int, max_depth=8, max_nodes=600, text_filter: str = "") -> list[str]:
    ax = backend()
    w = window_by(ax, window)
    lines = []
    f = text_filter.lower()
    for n in walk(ax, w, max_depth=max_depth, max_nodes=max_nodes):
        depth = n.path.count("/")
        bits = [n.role or "?"]
        for k, v in (("title", n.title), ("desc", n.desc), ("value", _s(n.value))):
            if v:
                bits.append(f'{k}="{v[:60]}"')
        line = f"{'  ' * depth}{n.path} " + " ".join(bits)
        if not f or f in line.lower():
            lines.append(line)
    return lines


def find(text: str, window: str | int | None = None, roles: list[str] | None = None, limit=30) -> list[dict]:
    ax = backend()
    wins = [window_by(ax, window)] if window not in (None, "") else windows(ax)
    t = text.lower()
    out = []
    for w in wins:
        for n in walk(ax, w):
            if roles and n.role not in roles:
                continue
            hay = " ".join(x for x in (n.title, n.desc, _s(n.value), label_of(ax, n) if n.role in ADJUSTABLE else None) if x).lower()
            if t in hay:
                out.append({"window": w.title, **describe(ax, n)})
                if len(out) >= limit:
                    return out
    return out


def press(path: str) -> dict:
    ax = backend()
    n = resolve(ax, path)
    if not ax.action(n.el, "AXPress"):
        raise AXError(f"{path} ({n.role}) can't be pressed. Its actions: {ax.actions(n.el)}")
    time.sleep(0.3)
    return {"pressed": path, "role": n.role, "label": label_of(ax, n)}


def _open_menu_items(ax, popup: Node) -> list[Node]:
    """Menu items of an opened popup: under the popup, or as a menu attached to the app."""
    items = [n for n in walk(ax, popup, max_depth=4, max_nodes=400) if n.role == "AXMenuItem"]
    if items:
        return items
    app = Node(ax.root(), "app", "AXApplication", None, None, None)
    for top in children(ax, app):
        if top.role == "AXMenu":
            items += [n for n in walk(ax, top, max_depth=3, max_nodes=400) if n.role == "AXMenuItem"]
    for w in windows(ax):  # some apps put the open menu inside the window
        for n in walk(ax, w, max_depth=6, max_nodes=1500):
            if n.role == "AXMenu":
                items += [m for m in walk(ax, n, max_depth=3, max_nodes=400) if m.role == "AXMenuItem"]
    return items


def _open(ax, el) -> bool:
    return ax.action(el, "AXPress") or ax.action(el, "AXShowMenu")


def _items_after_open(ax, popup: Node) -> list[Node]:
    """Open a popup and wait (up to ~2 s, reopening once) for its items to appear."""
    for attempt in range(2):
        if not _open(ax, popup.el):
            return []
        for _ in range(10):
            time.sleep(0.2)
            items = _open_menu_items(ax, popup)
            if items:
                return items
        ax.action(popup.el, "AXCancel")
        time.sleep(0.2)
    return []


def _choose_from_popup(ax, popup: Node, choice: str) -> bool:
    c = choice.lower()
    items = _items_after_open(ax, popup)
    for exact in (True, False):
        for n in items:
            t = (n.title or "").lower().strip()
            if (t == c) if exact else (c in t):
                ok = ax.action(n.el, "AXPress")
                time.sleep(0.4)
                return ok
    ax.action(popup.el, "AXCancel")
    return False


def _menu_items(ax, popup: Node) -> list[str]:
    names = [n.title for n in _items_after_open(ax, popup) if n.title]
    ax.action(popup.el, "AXCancel")
    return names


def controls_view(window: str | int) -> dict:
    """Switch a plugin window from its custom GUI ('Editor') to Logic's generic Controls view."""
    ax = backend()
    w = window_by(ax, window)
    for n in walk(ax, w, max_depth=5, max_nodes=400):
        if n.role not in ("AXPopUpButton", "AXMenuButton"):
            continue
        cur = (n.title if n.role == "AXMenuButton" else _s(n.value)) or ""
        if (n.desc or "").lower() == "view" or cur in ("Editor", "Controls"):
            if cur == "Controls":
                return {"window": w.title, "view": "Controls", "changed": False}
            if _choose_from_popup(ax, n, "Controls"):
                return {"window": w.title, "view": "Controls", "changed": True}
            items = _menu_items(ax, n)
            raise AXError(f"Found the View menu but no 'Controls' item. Its items: {items}")
    raise AXError(
        f"No Editor/Controls view menu found in '{w.title}'. Is it a plugin window? "
        "Use ui_dump on it to see what's there."
    )


def plugin_controls(window: str | int, name_filter: str = "", limit=200) -> dict:
    ax = backend()
    w = window_by(ax, window)
    f = name_filter.lower()
    params = _table_params(ax, w)
    if params:
        info = [_param_info(ax, p) for p in params if not f or f in p.name.lower()]
        return {"window": w.title, "plugin": _plugin_name(ax, w), "parameters": info[:limit],
                "note": "Set values in the units shown in 'display' (e.g. '-30 dB', '8 kHz', 'BandPass')."}
    items = []
    for n in walk(ax, w):
        if n.role in ADJUSTABLE:
            d = describe(ax, n)
            if d["label"] in (None, "Editor", "Controls"):
                continue
            if f and f not in (d["label"] or "").lower():
                continue
            items.append(d)
            if len(items) >= limit:
                break
    note = None
    if not items:
        note = ("No labelled controls found. The window is probably showing the plugin's own GUI: "
                "call plugin_controls_view first.")
    return {"window": w.title, "controls": items, **({"note": note} if note else {})}


def _match_control(ax, w: Node, name: str) -> Node:
    n_low = name.lower().strip()
    exact, partial = [], []
    for n in walk(ax, w):
        if n.role not in ADJUSTABLE:
            continue
        lab = (label_of(ax, n) or "").lower()
        if not lab:
            continue
        if lab == n_low:
            exact.append(n)
        elif n_low in lab:
            partial.append(n)
    hits = exact or partial
    if not hits:
        raise AXError(f"No control named '{name}' in '{w.title}'. Use plugin_controls to see the names.")
    if len(hits) > 1 and not exact:
        names = [label_of(ax, h) for h in hits[:10]]
        raise AXError(f"'{name}' matches several controls: {names}. Use the full name.")
    return hits[0]


def set_value(window: str | int, control: str, value: Any, tolerance: float = 0.01) -> dict:
    """Set a control by name (or by path like 'w2/0/5'), then read it back."""
    ax = backend()
    if not ("/" in control and control.startswith("w")):
        w0 = window_by(ax, window)
        if _table_params(ax, w0):
            return _set_table_param(ax, w0, _find_param(ax, w0, control), value)
    if "/" in control and control.startswith("w"):
        n = resolve(ax, control)
        w = resolve(ax, control.split("/")[0])
    else:
        w = window_by(ax, window)
        n = _match_control(ax, w, control)
    before = describe(ax, n)
    role = n.role

    if role == "AXPopUpButton":
        if not _choose_from_popup(ax, n, str(value)):
            raise AXError(f"Couldn't choose '{value}' in {before['label']}.")
    elif role in ("AXCheckBox", "AXRadioButton"):
        want = str(value).lower() in ("1", "true", "on", "yes")
        cur = _num(n.value) == 1
        if want != cur and not ax.action(n.el, "AXPress"):
            raise AXError(f"Couldn't toggle {before['label']}.")
    elif role in ("AXTextField", "AXComboBox"):
        if not ax.set(n.el, "AXValue", str(value)):
            raise AXError(f"{before['label']} refused the value.")
        ax.action(n.el, "AXConfirm")
    else:  # slider / incrementor / value indicator
        target = _num(value)
        if target is None:
            raise AXError(f"{before['label']} needs a number.")
        ok = ax.set(n.el, "AXValue", target)
        after = _num(resolve(ax, n.path).value) if ok else None
        if not ok or after is None or abs(after - target) > max(tolerance, abs(target) * tolerance):
            _step_towards(ax, n, target)
    time.sleep(0.15)
    after = describe(ax, resolve(ax, n.path))
    return {"window": w.title, "control": before["label"], "before": before, "after": after}


def _step_towards(ax, n: Node, target: float, max_steps=400):
    """Fallback for controls that ignore direct writes: increment/decrement until close."""
    acts = ax.actions(n.el)
    if "AXIncrement" not in acts:
        raise AXError(f"Control {n.path} ignored the value and can't be stepped. Actions: {acts}")
    last = None
    for _ in range(max_steps):
        cur = _num(resolve(ax, n.path).value)
        if cur is None:
            break
        if last is not None and cur == last:
            break  # hit the end of the range
        diff = target - cur
        if abs(diff) < 1e-6:
            return
        nxt = ax.action(n.el, "AXIncrement" if diff > 0 else "AXDecrement")
        if not nxt:
            break
        new = _num(resolve(ax, n.path).value)
        if new is None or (diff > 0 and new >= target) or (diff < 0 and new <= target):
            return
        last = cur


def open_plugin(track: str, plugin: str) -> dict:
    """Open a plugin's window from the Mixer by pressing its insert slot.

    Looks for a button whose text mentions the plugin, inside the part of the
    Mixer that also mentions the track name. Best effort: if Logic's layout
    differs, use ui_find + ui_press, or ask the user to double-click the slot."""
    ax = backend()
    t, p = track.lower(), plugin.lower()
    for w in windows(ax):
        for n in walk(ax, w, max_depth=24, max_nodes=60000):
            if n.role != "AXGroup":
                continue
            kids = children(ax, n)
            texts = " ".join(filter(None, [(k.title or "") + " " + (k.desc or "") + " " + (_s(k.value) or "") for k in kids])).lower()
            if t not in texts:
                continue
            for k in walk(ax, n, max_depth=4, max_nodes=300):
                lab = " ".join(filter(None, [k.title, k.desc, _s(k.value)])).lower()
                if p in lab and k.role in ("AXButton", "AXPopUpButton", "AXCheckBox", "AXGroup"):
                    before = {x.title for x in windows(ax)}
                    if ax.action(k.el, "AXPress"):
                        time.sleep(0.6)
                        new = [x.title for x in windows(ax) if x.title not in before]
                        return {"track": track, "plugin": plugin, "pressed": k.path, "new_windows": new}
    raise AXError(
        f"Couldn't find {plugin} on {track} in the Mixer. Make sure the Mixer is open on the same "
        "desktop with that strip visible, or double-click the plugin slot yourself."
    )


def _preset_popup(ax, w: Node) -> Node:
    for n in children(ax, w):
        if n.role == "AXPopUpButton" and (n.desc or "").lower() != "view":
            return n
    raise AXError(f"No preset menu found in '{w.title}'.")


def presets(window: str | int) -> dict:
    ax = backend()
    w = window_by(ax, window)
    pop = _preset_popup(ax, w)
    names = _menu_items(ax, pop)
    skip = {"Setting", "Undo", "Redo", "Next", "Previous", "Copy", "Paste", "Load…", "Save", "Save As…",
            "Save A Copy As…", "Save As Default", "Recall Default", "Delete", "AU Presets"}
    seen, out = set(), []
    for nm in names:
        if nm not in skip and not nm.startswith("Include ") and nm not in seen:
            seen.add(nm)
            out.append(nm)
    return {"window": w.title, "plugin": _plugin_name(ax, w), "current": _s(pop.value), "presets": out}


def load_preset(window: str | int, name: str) -> dict:
    ax = backend()
    w = window_by(ax, window)
    pop = _preset_popup(ax, w)
    before = _s(pop.value)
    if not _choose_from_popup(ax, pop, name):
        raise AXError(f"No preset matching '{name}'. Use plugin_presets to see the list.")
    after = _s(_preset_popup(ax, window_by(ax, window)).value)
    return {"window": w.title, "plugin": _plugin_name(ax, w), "before": before, "after": after}


# ---------------------------------------------------------------- Logic 13 Controls view table
# Each parameter is AXRow > AXCell > [AXStaticText "Name:", AXGroup value="<display>"
# (> AXSlider), AXSlider (the editable control, internal scale)]. Meters have no
# standalone slider and are read-only. The internal scale is unknown, so values are
# set by searching the slider until Logic's displayed text matches the target.

import re

_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def parse_display(text) -> float | None:
    """'-26.5 dB' -> -26.5, '11.6 kHz' -> 11600, '11592 Hz' -> 11592, '-inf' -> -1e9."""
    if text is None:
        return None
    t = str(text).strip().lower()
    if "inf" in t:
        return -1e9 if "-" in t else 1e9
    m = _NUM.search(t)
    if not m:
        return None
    v = float(m.group().replace(",", "."))
    if "khz" in t:
        v *= 1000
    return v


@dataclass
class Param:
    name: str
    row: Node
    display_node: Node | None
    slider: Node | None


def _table_params(ax, w: Node) -> list[Param]:
    out = []
    for n in walk(ax, w, max_depth=4, max_nodes=200):
        if n.role != "AXTable":
            continue
        for row in children(ax, n):
            if row.role != "AXRow":
                continue
            for cell in children(ax, row):
                kids = children(ax, cell)
                name = next((_s(k.value) or k.title for k in kids if k.role == "AXStaticText"), None)
                if not name:
                    continue
                disp = next((k for k in kids if k.role == "AXGroup"), None)
                slider = next((k for k in kids if k.role == "AXSlider"), None)
                out.append(Param(name.strip().rstrip(":").strip(), row, disp, slider))
    return out


def _param_info(ax, p: Param) -> dict:
    d = {"name": p.name, "display": _s(p.display_node.value) if p.display_node else None,
         "editable": p.slider is not None}
    if p.slider is not None:
        d["raw"] = _num(p.slider.value)
        mn, mx = _num(ax.attr(p.slider.el, "AXMinValue")), _num(ax.attr(p.slider.el, "AXMaxValue"))
        d["raw_range"] = [mn, mx]
        d["path"] = p.slider.path
    return d


def _find_param(ax, w: Node, name: str) -> Param:
    params = _table_params(ax, w)
    k = name.lower().strip().rstrip(":")
    exact = [p for p in params if p.name.lower() == k]
    part = [p for p in params if k in p.name.lower()]
    hits = exact or part
    if not hits:
        raise AXError(f"No parameter '{name}' in '{w.title}'. Parameters: {[p.name for p in params]}")
    if len(hits) > 1 and not exact:
        raise AXError(f"'{name}' matches several parameters: {[p.name for p in hits]}. Use the full name.")
    return hits[0]


def _read_display(ax, p: Param) -> str | None:
    if p.display_node is None:
        return None
    return _s(resolve(ax, p.display_node.path).value)


def _set_raw(ax, p: Param, raw: float) -> str | None:
    ax.set(p.slider.el, "AXValue", float(raw))
    time.sleep(0.06)
    return _read_display(ax, p)


def _set_table_param(ax, w: Node, p: Param, value) -> dict:
    if p.slider is None:
        raise AXError(f"'{p.name}' is read-only (a meter or display).")
    before = _param_info(ax, p)
    mn, mx = before["raw_range"]
    if mn is None or mx is None:
        raise AXError(f"'{p.name}' doesn't report its range, so it can't be set safely.")
    target = parse_display(value) if not isinstance(value, (int, float)) else float(value)
    want_text = str(value).strip().lower()

    if target is None or parse_display(before["display"]) is None:
        # Named choices (e.g. FilterType BandPass): scan the range for the matching label.
        steps = int(mx - mn) if (mx - mn) <= 200 and float(mx - mn).is_integer() else 200
        for i in range(steps + 1):
            raw = mn + (mx - mn) * i / steps
            disp = (_set_raw(ax, p, raw) or "").lower()
            if disp == want_text or (want_text and want_text in disp):
                break
        else:
            _set_raw(ax, p, before["raw"])
            raise AXError(f"'{p.name}' has no option '{value}'.")
    else:
        _search_numeric(ax, p, mn, mx, before["raw"], target)
    after = _param_info(ax, _find_param(ax, w, p.name))
    return {"window": w.title, "parameter": p.name, "before": before["display"], "after": after["display"],
            "requested": str(value)}


def nudge(window: str | int, control: str, delta: float) -> dict:
    """Move a numeric parameter by delta in its displayed units (e.g. -4 for 4 dB lower)."""
    ax = backend()
    w = window_by(ax, window)
    prm = _find_param(ax, w, control)
    cur = parse_display(_read_display(ax, prm))
    if cur is None:
        raise AXError(f"'{prm.name}' isn't numeric; use plugin_set with the option name.")
    disp = _read_display(ax, prm) or ""
    unit = disp.split()[-1] if " " in disp.strip() else ""
    target = cur + float(delta)
    shown = f"{target / 1000:g} kHz" if unit.lower() == "khz" else f"{target:g} {unit}".strip()
    return _set_table_param(ax, w, prm, shown)


def _search_numeric(ax, p: Param, mn: float, mx: float, start_raw: float, target: float):
    """Move the slider from where it is toward the target display value, without
    jumping to the ends of its range (that would be audible during playback).
    Secant steps from nearby points; falls back to bisection if that stalls."""
    tol = max(abs(target) * 0.002, 0.05)
    span = mx - mn
    clamp = lambda r: min(max(r, mn), mx)
    r0 = clamp(start_raw if start_raw is not None else (mn + mx) / 2)
    d0 = parse_display(_set_raw(ax, p, r0))
    if d0 is None:
        raise AXError(f"Couldn't read '{p.name}' as a number.")
    best = (abs(d0 - target), r0)
    if best[0] <= tol:
        return
    step = span * 0.01 * (1 if r0 < mx else -1)
    r1, d1 = r0, d0
    for _ in range(6):  # find a nearby point whose display differs
        r1 = clamp(r1 + step)
        d1 = parse_display(_set_raw(ax, p, r1))
        if d1 is not None and d1 != d0:
            break
        step *= 3
    else:
        _set_raw(ax, p, r0)
        raise AXError(f"'{p.name}' didn't change when moved; it may be locked or read-only.")
    if abs(d1 - target) < best[0]:
        best = (abs(d1 - target), r1)
    rising = (d1 - d0) / (r1 - r0) > 0
    lo, hi = mn, mx
    for _ in range(25):
        if best[0] <= tol:
            break
        # keep a bracket from what we've seen, for the bisection fallback
        for r, d in ((r0, d0), (r1, d1)):
            if (d < target) == rising:
                lo = max(lo, r)
            else:
                hi = min(hi, r)
        slope = (d1 - d0) / (r1 - r0) if r1 != r0 else 0
        r2 = r1 + (target - d1) / slope if slope else (lo + hi) / 2
        if not (lo <= r2 <= hi):
            r2 = (lo + hi) / 2
        d2 = parse_display(_set_raw(ax, p, r2))
        if d2 is None:
            break
        if abs(d2 - target) < best[0]:
            best = (abs(d2 - target), r2)
        r0, d0, r1, d1 = r1, d1, r2, d2
        if hi - lo < 1e-6:
            break
    _set_raw(ax, p, best[1])


# ---------------------------------------------------------------- menus (e.g. inserting plugins)

def menu_select(path: str, items: list[str]) -> dict:
    """Open the menu of the element at `path` and walk `items` (e.g. ["Dynamics",
    "Noise Gate", "Mono"]), pressing the last. Used to insert a plugin from an
    empty insert slot, or any other Logic menu."""
    ax = backend()
    el = resolve(ax, path)
    if not (ax.action(el.el, "AXShowMenu") or ax.action(el.el, "AXPress")):
        raise AXError(f"{path} ({el.role}) won't open a menu. Its actions: {ax.actions(el.el)}")
    scope = el
    chosen = []
    for depth, want in enumerate(items):
        found = None
        for _ in range(10):
            time.sleep(0.2)
            cands = [n for n in _open_menu_items(ax, scope)] or _open_menu_items(ax, el)
            w = want.lower().strip()
            found = next((n for n in cands if (n.title or "").lower().strip() == w), None) or \
                next((n for n in cands if w in (n.title or "").lower()), None)
            if found:
                break
        if not found:
            titles = sorted({n.title for n in _open_menu_items(ax, scope) if n.title})[:60]
            ax.action(el.el, "AXCancel")
            raise AXError(f"No menu item '{want}' at step {depth + 1}. Items there: {titles}")
        chosen.append(found.title)
        last = depth == len(items) - 1
        if not ax.action(found.el, "AXPress") and not last:
            ax.action(found.el, "AXShowMenu")
        scope = found
    time.sleep(0.5)
    return {"opened": path, "chose": chosen}


# ---------------------------------------------------------------- transport (no keyboard focus needed)

_TRANSPORT = {
    "play": ["play"],
    "stop": ["stop"],
    "record": ["record"],
    "cycle": ["cycle"],
    "go_to_start": ["go to beginning", "go to start", "beginning"],
    "rewind": ["rewind"],
    "forward": ["forward", "fast forward"],
}


def _main_window(ax) -> Node:
    wins = windows(ax)
    main = [w for w in wins if _s(ax.attr(w.el, "AXSubrole")) == "AXStandardWindow"]
    if not main:
        raise AXError("Logic's main window isn't open.")
    return main[0]


def transport(action: str) -> dict:
    """Press a control-bar button in Logic (play, stop, cycle, go_to_start, ...) through
    Accessibility, so it works even when another app is in front."""
    ax = backend()
    a = action.lower().strip()
    names = _TRANSPORT.get(a, [a])
    w = _main_window(ax)
    buttons = [n for n in walk(ax, w, max_depth=8, max_nodes=6000)
               if n.role in ("AXButton", "AXCheckBox")]

    def text(n):
        return " ".join(filter(None, [n.desc, n.title, _s(ax.attr(n.el, "AXHelp"))])).lower()

    for nm in names:
        exact = [n for n in buttons if (n.desc or n.title or "").lower().strip() == nm]
        hit = exact[0] if exact else next((n for n in buttons if nm in text(n)), None)
        if hit:
            if not ax.action(hit.el, "AXPress"):
                raise AXError(f"Found '{action}' ({hit.path}) but it didn't respond.")
            time.sleep(0.2)
            return {"action": action, "pressed": hit.path,
                    "state": _num(resolve(ax, hit.path).value)}
    found = sorted({(n.desc or n.title) for n in buttons if (n.desc or n.title)})[:80]
    raise AXError(f"No '{action}' button in Logic's control bar. Buttons seen: {found}")


def _in_track_list(n: Node) -> bool:
    a = n
    while a is not None:
        if (a.desc or "") in ("Tracks header", "Tracks contents"):
            return True
        a = a.parent
    return False


def strip_context(window: str | int, text: str, up: int = 2, depth: int = 4, limit: int = 3) -> list[str]:
    """Search the WHOLE window for elements mentioning `text` (e.g. a track name) and
    print the surrounding part of the UI (a channel strip with its insert slots).
    Matches in the track list (headers/regions) are skipped; use select_track for those."""
    ax = backend()
    w = window_by(ax, window)
    t = text.lower()
    out, shown = [], set()
    skipped_tracklist = 0
    for n in walk(ax, w, max_depth=30, max_nodes=80000):
        hay = " ".join(filter(None, [n.title, n.desc, _s(n.value)])).lower()
        if t not in hay:
            continue
        if _in_track_list(n):
            skipped_tracklist += 1
            continue
        anc = n
        for _ in range(up):  # climb a little, but never to the whole window
            if anc.parent is not None and "/" in anc.parent.path:
                anc = anc.parent
        if anc.path in shown:
            continue
        shown.add(anc.path)
        out.append(f"--- match at {n.path} ({n.role}); context from {anc.path}")
        base = anc.path.count("/")
        for m in walk(ax, anc, max_depth=depth, max_nodes=250):
            if _in_track_list(m):
                continue
            bits = [m.role or "?"]
            for k, v in (("title", m.title), ("desc", m.desc), ("value", _s(m.value))):
                if v:
                    bits.append(f'{k}="{v[:50]}"')
            acts = ax.actions(m.el)
            if acts and m.role not in ("AXStaticText",):
                bits.append(f"actions={','.join(a.replace('AX', '') for a in acts)}")
            out.append(f"{'  ' * (m.path.count('/') - base)}{m.path} " + " ".join(bits))
        if len(shown) >= limit:
            break
    if not out and skipped_tracklist:
        out.append(f"'{text}' is only in the track list (no Mixer strip or inspector shows it). "
                   "Use select_track to select it so the inspector shows its channel strip, or open "
                   "the Mixer (X) and scroll it into view, then search again.")
    if not out:
        out.append(f"Nothing mentioning '{text}' in '{w.title}'. Is the Mixer open and that strip visible?")
    return out


def select_track(name: str) -> dict:
    """Select a track by name via its header's 'Has Focus' control, without needing Logic
    in front. The inspector then shows its channel strip (inserts included)."""
    ax = backend()
    w = _main_window(ax)
    k = name.lower().strip()
    headers = []
    for n in walk(ax, w, max_depth=12, max_nodes=20000):
        if n.role == "AXLayoutItem" and (n.desc or "").startswith("Track ") and _in_track_list(n):
            headers.append(n)
    def track_name(h):
        d = h.desc or ""
        return d[d.find("\u201c") + 1: d.rfind("\u201d")] if "\u201c" in d else d
    exact = [h for h in headers if track_name(h).lower() == k]
    part = [h for h in headers if k in track_name(h).lower()]
    hits = exact or part
    if not hits:
        raise AXError(f"No track named '{name}' in the track list.")
    if len(hits) > 1 and not exact:
        raise AXError(f"'{name}' matches several tracks: {[track_name(h) for h in hits[:10]]}")
    h = hits[0]
    kids = children(ax, h)
    focus = next((c for c in kids if c.role == "AXRadioButton" and (c.desc or "") == "Has Focus"), None)
    btn = next((c for c in kids if c.role == "AXButton" and (c.desc or "").startswith("Track ")), None)
    pressed = None
    for c in (focus, btn):
        if c is not None and ax.action(c.el, "AXPress"):
            pressed = c.desc
            break
    if not pressed:
        raise AXError(f"Couldn't select '{track_name(h)}'.")
    time.sleep(0.3)
    now = next((c for c in children(ax, resolve(ax, h.path)) if (c.desc or "") == "Has Focus"), None)
    return {"track": track_name(h), "pressed": pressed,
            "has_focus": None if now is None else _num(now.value)}


# ---------------------------------------------------------------- Mixer strips (Logic 13 layout)
# Mixer = AXLayoutArea desc="Mixer"; each strip is an AXLayoutItem whose child
# AXTextField desc="name" holds the track name. A filled insert slot is an AXGroup
# desc="audio plug-in" with [bypass, open, list]; an empty slot is an AXButton
# desc="audio plug-in" that opens the plug-in menu. Logic only lists strips that are
# scrolled into view, so we scroll the Mixer to find off-screen ones (outputs, master).

_POS = re.compile(r"x:\s*(-?[\d.]+)\s+y:\s*(-?[\d.]+)")


def _pos(ax, el) -> tuple[float, float]:
    v = ax.attr(el, "AXPosition")
    m = _POS.search(str(v)) if v is not None else None
    return (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)


def _mixer_areas(ax) -> list[Node]:
    """All areas Logic labels 'Mixer': the real Mixer and the inspector's channel strips.
    Biggest first (the real Mixer usually shows many strips, the inspector two)."""
    w = _main_window(ax)
    areas = [n for n in walk(ax, w, max_depth=10, max_nodes=20000)
             if n.role == "AXLayoutArea" and (n.desc or "") == "Mixer"]
    if not areas:
        raise AXError("The Mixer isn't open in Logic's main window. Ask the user to press X.")
    # the real Mixer scrolls sideways; the inspector's two strips don't. Then most strips.
    return sorted(areas, key=lambda a: (_scroll_area(a) is None, -len(children(ax, a))))


def _mixer_area(ax) -> Node:
    return _mixer_areas(ax)[0]


def _strip_name(ax, strip: Node) -> str | None:
    for c in children(ax, strip):
        if c.role == "AXTextField" and (c.desc or "") == "name":
            return _s(c.value)
    return None


def _strips(ax, area: Node) -> list[tuple[str, Node]]:
    return [(nm, s) for s in children(ax, area) if s.role == "AXLayoutItem"
            for nm in [_strip_name(ax, s)] if nm]


def _scroll_area(area: Node) -> Node | None:
    a = area.parent
    while a is not None:
        if a.role == "AXScrollArea":
            return a
        a = a.parent
    return None


def _find_strip(ax, track: str) -> Node:
    k = track.lower().strip()

    def look():
        areas = _mixer_areas(ax)
        strips = [x for a in areas for x in _strips(ax, a)]
        exact = [s for nm, s in strips if nm.lower() == k]
        part = [s for nm, s in strips if k in nm.lower()]
        return areas, strips, (exact or part)

    areas, strips, hits = look()
    if hits:
        return hits[0]
    # off-screen: page through each Mixer area's scroll view, both ways
    for idx in range(len(areas)):
        sa = _scroll_area(areas[idx])
        if sa is None:
            continue
        for direction in ("AXScrollRightByPage", "AXScrollLeftByPage"):
            for _ in range(25):
                if not ax.action(sa.el, direction):
                    break
                time.sleep(0.15)
                areas, strips, hits = look()
                if hits:
                    return hits[0]
                if idx < len(areas):
                    sa = _scroll_area(areas[idx]) or sa
    names = [nm for nm, _ in strips][:40]
    hint = ""
    if len(areas) == 1 and len(names) <= 2:
        hint = (" Only the inspector's strips are visible, so the Mixer itself seems closed: "
                "ask the user to press X in Logic.")
    raise AXError(f"No Mixer strip named '{track}'. Visible strips: {names}.{hint}")


def _slots(ax, strip: Node):
    filled, empty = [], []
    for c in children(ax, strip):
        if (c.desc or "") != "audio plug-in":
            continue
        if c.role == "AXGroup":
            filled.append(c)
        elif c.role == "AXButton":
            empty.append(c)
    key = lambda n: _pos(ax, n.el)[1]
    return sorted(filled, key=key), sorted(empty, key=key)


def mixer_strips() -> list[dict]:
    ax = backend()
    out = []
    areas = _mixer_areas(ax)
    for i, a in enumerate(areas):
        where = "mixer" if (_scroll_area(a) is not None or len(children(ax, a)) > 2) else "inspector"
        for nm, s in _strips(ax, a):
            f, e = _slots(ax, s)
            out.append({"name": nm, "where": where, "plugins": len(f), "empty_slots": len(e),
                        "path": s.path})
    return out


def strip_plugins(track: str, open_windows: bool = True) -> dict:
    """List a strip's plug-in slots in order and (by default) open each plug-in window.
    Plug-in names come from the opened windows' headers."""
    ax = backend()
    strip = _find_strip(ax, track)
    name = _strip_name(ax, strip)
    filled, empty = _slots(ax, strip)
    seen = {(w.title, _plugin_name(ax, w)) for w in windows(ax)}
    slots, opened = [], []
    for i, g in enumerate(filled, 1):
        kids = children(ax, g)
        byp = next((k for k in kids if (k.desc or "") == "bypass"), None)
        opn = next((k for k in kids if (k.desc or "") == "open"), None)
        info = {"slot": i, "bypass_button": None if byp is None else _s(byp.value)}
        if open_windows and opn is not None:
            ax.action(opn.el, "AXPress")
            time.sleep(0.4)
            for w in windows(ax):  # the window that appeared belongs to this slot
                key = (w.title, _plugin_name(ax, w))
                if key not in seen and _plugin_name(ax, w):
                    seen.add(key)
                    info["window"] = f"{w.title} / {_plugin_name(ax, w).split(' (')[0]}"
                    opened.append(info["window"])
        slots.append(info)
    return {"track": name, "plugins": len(filled), "empty_slots": len(empty), "slots": slots,
            "opened_windows": opened,
            "note": "Address each window as 'track / plugin' with the plugin tools."}


def insert_plugin(track: str, items: list[str]) -> dict:
    """Insert a plug-in into the first empty slot after the strip's existing plug-ins,
    choosing it through the plug-in menu, e.g. ['Dynamics', 'Noise Gate', 'Mono']."""
    ax = backend()
    strip = _find_strip(ax, track)
    filled, empty = _slots(ax, strip)
    if not empty:
        raise AXError(f"No empty insert slot on '{_strip_name(ax, strip)}'.")
    last_y = max((_pos(ax, g.el)[1] for g in filled), default=-1e9)
    below = [e for e in empty if _pos(ax, e.el)[1] > last_y]
    slot = (below or empty)[0]
    r = menu_select(slot.path, items)
    after_f, _ = _slots(ax, _find_strip(ax, track))
    return {"track": _strip_name(ax, strip), "chose": r["chose"],
            "plugins_before": len(filled), "plugins_after": len(after_f)}
