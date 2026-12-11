#!/usr/bin/env bash
# Example: make the pet speak via the local control API.
# Requires the pet (or viewer/server.py) running on 127.0.0.1:8765
# and the VOICEVOX engine on 127.0.0.1:50021.
# Usage: ./speak.sh "こんにちは" [speaker_id]
set -euo pipefail
TEXT="${1:?usage: speak.sh TEXT [speaker_id]}"
SPEAKER="${2:-4}"
python3 - "$TEXT" "$SPEAKER" <<'PY'
import json, sys, urllib.request
body = json.dumps({"speak": sys.argv[1], "speaker": int(sys.argv[2])}).encode()
req = urllib.request.Request("http://127.0.0.1:8765/state", data=body,
                             headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(req, timeout=60).read().decode())
PY
