#!/usr/bin/env python3
"""Viewer server: static files + /state control endpoint.

Binds to 127.0.0.1 only. Control it locally (or via SSH) with:
  curl -X POST localhost:8765/state -d '{"caption":"こんにちは","captionSec":4}'
  curl -X POST localhost:8765/state -d '{"bounce":1}'
  curl -X POST localhost:8765/state -d '{"mouthOpen":0.8,"tilt":2}'
"""
import json
import time
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
STATE = {"mouthOpen": 0.0, "tilt": 0.0, "bounce": 0, "caption": "", "captionUntil": 0,
         "speakId": 0, "speaker": 4}
VOICEVOX = "http://127.0.0.1:50021"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path == "/state":
            body = json.dumps(STATE).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/state":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_error(400)
            return
        if "mouthOpen" in data:
            STATE["mouthOpen"] = max(0.0, min(1.0, float(data["mouthOpen"])))
        if "tilt" in data:
            STATE["tilt"] = float(data["tilt"])
        if "bounce" in data:
            STATE["bounce"] = int(data["bounce"])
        if "caption" in data:
            STATE["caption"] = str(data["caption"])
            sec = float(data.get("captionSec", 4))
            STATE["captionUntil"] = int((time.time() + sec) * 1000)
        if "speaker" in data:
            STATE["speaker"] = int(data["speaker"])
        if "speak" in data:
            text = str(data["speak"])
            speaker = int(data.get("speaker", STATE["speaker"]))
            try:
                q = urllib.parse.urlencode({"text": text, "speaker": speaker})
                req = urllib.request.Request(f"{VOICEVOX}/audio_query?{q}", data=b"", method="POST")
                query = json.loads(urllib.request.urlopen(req, timeout=30).read())
                query["speedScale"] = float(data.get("speed", 1.0))
                req = urllib.request.Request(
                    f"{VOICEVOX}/synthesis?speaker={speaker}",
                    data=json.dumps(query).encode(),
                    headers={"Content-Type": "application/json"}, method="POST")
                wav = urllib.request.urlopen(req, timeout=60).read()
                (ROOT / "voice.wav").write_bytes(wav)
                STATE["caption"] = text
                STATE["captionUntil"] = int((time.time() + 30) * 1000)
                STATE["speakId"] += 1
            except Exception as e:
                STATE["caption"] = f"(音声合成エラー: {e})"
                STATE["captionUntil"] = int((time.time() + 6) * 1000)
        body = json.dumps(STATE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
