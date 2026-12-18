"""Diagnostics for the no-linking plugin control: `logic-mix-ax`.

  logic-mix-ax windows                 list Logic's open windows
  logic-mix-ax controls "<window>"     list a plugin window's parameters
  logic-mix-ax view "<window>"         switch a plugin window to Controls view
  logic-mix-ax presets "<window>"      list the plugin's presets
  logic-mix-ax dump "<window>" [filter] show the raw UI tree (paste this to Claude if stuck)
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
        elif cmd == "presets":
            print(json.dumps(ax.presets(args[1]), indent=2))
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
