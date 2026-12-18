"""Diagnostics for the no-linking plugin control: `logic-mix-ax`.

  logic-mix-ax windows                 list Logic's open windows
  logic-mix-ax controls "<window>"     list a plugin window's parameters
  logic-mix-ax view "<window>"         switch a plugin window to Controls view
  logic-mix-ax presets "<window>"      list the plugin's presets
  logic-mix-ax set "<window>" <param> <value>   e.g. set "-LEADS BUSS-" Threshold "-30 dB"
  logic-mix-ax nudge "<window>" <param> <delta> e.g. nudge "-LEADS BUSS-" Threshold -4
  logic-mix-ax select "<track name>"   select a track (its strip appears in the inspector)
  logic-mix-ax strips                  list Mixer strips in view
  logic-mix-ax open "<track name>"     open every plug-in on that Mixer strip
  logic-mix-ax dump "<window>" [filter] show the raw UI tree (first part of the window)
  logic-mix-ax strip "<window>" "<text>"  search the whole window and show the channel
                                       strip around it, e.g. strip "25thWedNov2026 - Tracks" "MASTER"
"""

import json
import sys

from . import ax


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    try:
        cmd = args[0]
        if cmd == "windows":
            print(json.dumps(ax.list_windows(), indent=2))
        elif cmd == "controls":
            print(json.dumps(ax.plugin_controls(args[1], args[2] if len(args) > 2 else ""), indent=2))
        elif cmd == "view":
            print(json.dumps(ax.controls_view(args[1]), indent=2))
        elif cmd == "set":
            print(json.dumps(ax.set_value(args[1], args[2], args[3]), indent=2))
        elif cmd == "nudge":
            print(json.dumps(ax.nudge(args[1], args[2], float(args[3])), indent=2))
        elif cmd == "presets":
            print(json.dumps(ax.presets(args[1]), indent=2))
        elif cmd == "strips":
            print(json.dumps(ax.mixer_strips(), indent=2))
        elif cmd == "open":
            print(json.dumps(ax.strip_plugins(args[1]), indent=2))
        elif cmd == "select":
            print(json.dumps(ax.select_track(args[1]), indent=2))
        elif cmd == "strip":
            print("\n".join(ax.strip_context(args[1], args[2])))
        elif cmd == "dump":
            print("\n".join(ax.dump(args[1], text_filter=args[2] if len(args) > 2 else "")))
        else:
            print(__doc__)
            sys.exit(1)
    except ax.AXError as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
