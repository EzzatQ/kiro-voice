#!/usr/bin/env python3
"""Room-speaker demo: put the Home Assistant token into the app's own secrets (data/secrets/home.json, 0600).

Run it in your own terminal. The token is asked for and never printed:
    python3 tools/satellite_setup.py --url http://homeassistant.local:8123 --device-id <id> --agent conversation.<agent>
Then restart the app.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.home import write_secret  # noqa: E402


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--url", required=True)
    ask.add_argument("--device-id", default="", help="the speaker's device, so \"the lamp\" means the one in its room")
    ask.add_argument("--agent", default="", help="asked when no local sentence matches")
    args = ask.parse_args()
    token = getpass.getpass("Home Assistant token: ").strip()
    if not token:
        print("no token given", file=sys.stderr)
        return 1
    data = Path(os.environ.get("KIROCREW_HOME", Path.home() / ".kiro/crew")) / "apps/kiro-voice/data"
    path = write_secret(data, {"url": args.url, "device_id": args.device_id, "agent": args.agent, "token": token})
    print(f"wrote {path} (0600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
