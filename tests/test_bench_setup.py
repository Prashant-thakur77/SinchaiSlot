"""`make bench-setup` against a stand-in for the USB port of ESP32 A (a pseudo-terminal)."""

import json
import os
import pty
import re
import threading
import tty
from pathlib import Path

from sinchai_api import bench_setup

FIRMWARE = Path(__file__).resolve().parents[1] / "services/edge/bench/src/controller.cpp"


def test_the_board_gets_the_wifi_the_address_and_the_secret(monkeypatch, capsys):
    ours, theirs = pty.openpty()
    tty.setraw(ours)
    tty.setraw(theirs)
    got: list[dict] = []

    def board():
        text = b""
        while not got:
            text += os.read(ours, 1024)
            for line in text.split(b"\n")[:-1]:
                if line.strip():
                    got.append(json.loads(line))
        os.write(ours, b"setup saved\r\n")

    threading.Thread(target=board, daemon=True).start()
    monkeypatch.setattr(bench_setup.time, "sleep", lambda s: None)
    monkeypatch.setenv("WIFI_PASSWORD", "wifi-password-1")
    monkeypatch.setattr("sys.argv", ["bench_setup", "--port", os.ttyname(theirs), "--ssid", "Hotspot", "--address", "192.168.4.2"])
    assert bench_setup.main() == 0
    said = capsys.readouterr().out
    m = got[0]
    assert m["type"] == "setup" and m["ssid"] == "Hotspot" and m["wpa"] == "wifi-password-1" and m["broker"] == "192.168.4.2" and m["secret"] and m["mqpass"]
    assert "Saved" in said and not any(m[k] in said for k in ("wpa", "secret", "mqpass"))
    # every field is one that the board stores
    stored = re.search(r'for \(const char \*key : \{([^}]*)\}\)', FIRMWARE.read_text()).group(1)
    assert set(m) - {"type"} == set(re.findall(r'"(\w+)"', stored))


def test_it_says_what_is_wrong_without_a_board(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["bench_setup"])
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.setattr(bench_setup, "ports", lambda: [])
    assert bench_setup.main() == 1 and "No ESP32 found" in capsys.readouterr().out
    monkeypatch.setattr(bench_setup, "ports", lambda: ["/dev/cu.a", "/dev/cu.b"])
    assert bench_setup.main() == 1 and "More than one board" in capsys.readouterr().out
