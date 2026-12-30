"""A stand-in for api.sarvam.ai that is as strict as its reference pages (read on 30 December 2026):
https://docs.sarvam.ai/api-reference/speech-to-text/transcribe and .../text-to-speech/convert

Run it on its own to try the call screen without a key:  python tests/fake_sarvam.py 8199 "हाँ, बुक कर दीजिए।"
"""

from __future__ import annotations

import base64
import io
import json
import math
import struct
import sys
import threading
import wave
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "test-key"
HEARS = {"unknown", "hi-IN", "mai-IN", "en-IN", "bn-IN", "ne-IN"}  # bho-IN does not exist there
SPEAKS = {"bn-IN", "en-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}
VOICES = {"shubh_hi_customer", "dev_en_conversational"}


def tone(seconds: float = 0.6, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i * 2 * math.pi * 330 / rate))) for i in range(int(seconds * rate))))
    return out.getvalue()


class FakeSarvam:
    def __init__(self, port: int = 0, answers: list[str] | None = None) -> None:
        self.answers = answers or []  # what the next recordings say; the last one is said again and again
        self.fail: list[int] = []  # status codes of the next requests
        self.spoken: list[dict] = []
        self.heard: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None: ...

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                status, out = outer.answer(self.path, self.headers, body)
                raw = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, path: str, headers, body: bytes) -> tuple[int, dict]:
        def no(status: int, code: str, message: str) -> tuple[int, dict]:
            return status, {"error": {"request_id": "r", "message": message, "code": code}}

        if headers.get("api-subscription-key") != KEY:
            return no(403, "invalid_api_key_error", "Invalid API key")
        if self.fail:
            return no(self.fail.pop(0), "internal_server_error", "told to fail")
        if path == "/text-to-speech":
            q = json.loads(body)
            if q["language_code"] not in SPEAKS or not 1 <= len(q["text"]) <= 2500 or q["model"] != "bulbul:v4-flash" or q["speaker"] not in VOICES \
                    or not 0.5 <= q.get("pace", 1) <= 2 or q.get("output_audio_codec") not in ("mp3", "wav"):
                return no(400, "invalid_request_error", f"bad request {q}")
            self.spoken.append(q)
            return 200, {"request_id": "r", "audios": [base64.b64encode(tone()).decode()]}
        if path == "/speech-to-text":
            form = message_from_bytes(b"Content-Type: " + headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            q = {p.get_param("name", header="content-disposition"): p for p in form.get_payload()}
            text = {k: p.get_payload(decode=True).decode() for k, p in q.items() if k != "file"}
            if text["model"] != "saaras:v4" or text["mode"] != "transcribe" or text["language_code"] not in HEARS:
                return no(400, "invalid_request_error", f"bad request {text}")
            self.heard.append({**text, "audio": q["file"].get_payload(decode=True), "mime": q["file"].get_content_type(), "name": q["file"].get_filename()})
            said = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0] if self.answers else ""
            return 200, {"request_id": "r", "transcript": said, "language_code": text["language_code"]}
        return no(404, "not_found_error", path)


if __name__ == "__main__":
    fake = FakeSarvam(int(sys.argv[1]), sys.argv[2:])
    print(f"SARVAM_BASE_URL={fake.url} SARVAM_API_KEY={KEY}", flush=True)
    threading.Event().wait()
