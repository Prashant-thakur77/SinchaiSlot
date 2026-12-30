"""The call and the real small pump on the table, on Windows, macOS or Linux (docs/bench.md). Ctrl-C stops all of it.

    uv run python infra/demo/table.py --replay        rehearse without boards; everything is marked REPLAY
    uv run python infra/demo/table.py --port COM9     listen to ESP32 A, the board with the keypad
"""

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
NEXT = WEB / "node_modules" / "next" / "dist" / "bin" / "next"


def used(port: int) -> bool:
    try:
        socket.create_connection(("localhost", port), 1).close()
        return True
    except OSError:
        return False


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def main() -> None:
    p = argparse.ArgumentParser(description="The call and the real small pump.")
    p.add_argument("--port", default="auto", help="the USB port of ESP32 A, for example COM9; not needed when only A is plugged in")
    p.add_argument("--replay", action="store_true", help="no boards: a rehearsal, marked REPLAY")
    p.add_argument("--api", type=int, default=8000, help="port of the API")
    p.add_argument("--web", type=int, default=3000, help="port of the pages")
    a = p.parse_args()
    for port in (a.api, a.web):
        if used(port):
            sys.exit(f"Port {port} is in use. Choose others: --api 8100 --web 3100 (with make: API_PORT=8100 WEB_PORT=3100)")
    node, npx = shutil.which("node"), shutil.which("npx")
    if not node or not npx:
        sys.exit("Node.js is missing. Install the LTS version from https://nodejs.org, open a new window and try again.")
    secret = ROOT / ".env"
    if not secret.exists() or not any(line.startswith("SARVAM_API_KEY=") and line.strip()[15:] for line in secret.read_text(encoding="utf8").splitlines()):
        print("No SARVAM_API_KEY in .env: the calls will be in writing only.", flush=True)
    env = {k: v for k, v in os.environ.items() if k != "BENCH"} | {
        "PYTHONUTF8": "1", "BENCH_USB": "replay" if a.replay else a.port, "API_INTERNAL_URL": f"http://localhost:{a.api}", "WEB_PORT": str(a.web)}
    if not NEXT.exists():
        print("Fetching the parts of the web app, once…", flush=True)
        subprocess.run([npx, "--yes", "pnpm@12.14.0", "install", "--frozen-lockfile"], cwd=WEB, env=env, check=True)
    print("Building the web app, about a minute the first time…", flush=True)
    built = subprocess.run([node, str(NEXT), "build"], cwd=WEB, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if built.returncode:
        sys.exit(built.stdout.decode("utf8", "replace") + "\nThe web app could not be built.")
    endings = [getattr(signal, x) for x in ("SIGTERM", "SIGHUP") if hasattr(signal, x)]
    for x in endings:  # a closed window stops everything too; Windows does that by itself
        signal.signal(x, lambda *_: sys.exit(0))
    running: list[subprocess.Popen] = []
    try:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "sinchai_api.main:app", "--port", str(a.api), "--log-level", "warning"], cwd=ROOT, env=env)
        running.append(api)
        web = subprocess.Popen([node, str(NEXT), "start", "-p", str(a.web)], cwd=WEB, env=env, stdout=subprocess.DEVNULL)
        running.append(web)
        while not (answers(f"http://localhost:{a.api}/health") and answers(f"http://localhost:{a.web}/join")):
            if api.poll() is not None or web.poll() is not None:
                sys.exit("The app stopped. The lines above say why.")
            time.sleep(1)
        print(f"\nThe farmer's phone:  http://localhost:{a.web}/phone\nThe real pump:       http://localhost:{a.web}/bench\nCtrl-C stops the app.", flush=True)
        if shutil.which("openssl"):  # https, which a phone needs before it gives its microphone to a page
            running.append(subprocess.Popen([node, str(WEB / "scripts" / "phone-https.mjs")], cwd=ROOT, env=env))
        while api.poll() is None and web.poll() is None:
            time.sleep(1)
        sys.exit("The app stopped. The lines above say why.")
    except KeyboardInterrupt:
        pass
    finally:
        for x in (signal.SIGINT, *endings):  # a second Ctrl-C must not stop the stopping
            signal.signal(x, signal.SIG_IGN)
        for x in running:
            x.terminate()
        for x in running:
            x.wait(20)


if __name__ == "__main__":
    main()
