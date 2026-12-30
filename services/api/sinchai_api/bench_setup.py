"""Tell ESP32 A its Wi-Fi, where the app is and the secret, over the USB cable. Run once, and again when one of them changes.

    make bench-setup                      asks for the Wi-Fi and finds the board by itself
    make bench-setup PORT=/dev/cu.usbserial-0001

The board keeps it in flash. The secret and the passwords go over the cable only and are not printed.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import socket
import subprocess
import sys
import time

from serial import Serial, SerialException
from serial.tools import list_ports

from .settings import settings

CHIPS = {0x10C4, 0x1A86, 0x0403, 0x303A}  # the USB chips on ESP32 boards: Silicon Labs, WCH, FTDI, Espressif


class OtherSketch(Exception):
    """The board has the controller of Kit/firmware on it."""


def ports() -> list[str]:
    return [p.device for p in list_ports.comports() if p.vid in CHIPS]


def my_address() -> str:
    """The laptop's address in its Wi-Fi. No packet is sent: the system only says which way it would go."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]


def my_name() -> str:
    """The name a Mac answers to in its own network, without `.local`; empty on another system."""
    if sys.platform != "darwin":
        return ""
    return subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip()


def setup_line(ssid: str, wpa: str, address: str, name: str) -> bytes:
    s = settings()
    return json.dumps({"type": "setup", "ssid": ssid, "wpa": wpa, "broker": address, "brokername": name, "mquser": s.mqtt_user,
                       "mqpass": s.mqtt_password, "secret": s.edge_secret}, separators=(",", ":")).encode() + b"\n"


def talk(port: str, line: bytes) -> bool:
    with Serial(port, 115200, timeout=0.5) as board:
        # Opening the port restarts most boards. Harsh's controller takes every byte on this port for a pressed key, so listen first.
        end = time.monotonic() + 2.5
        while time.monotonic() < end:
            if re.match(rb"B [A-Z_]+ [01] \d+ ", board.readline()):
                raise OtherSketch
        for _ in range(3):
            board.reset_input_buffer()
            board.write(b"\n" + line)
            end = time.monotonic() + 4
            while time.monotonic() < end:
                if b"setup saved" in board.readline():
                    return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=os.getenv("PORT") or None)
    ap.add_argument("--ssid", default=os.getenv("WIFI_NAME"))
    ap.add_argument("--address", help="the laptop's address, if the one that is found is wrong")
    a = ap.parse_args()
    found = [a.port] if a.port else ports()
    if len(found) != 1:
        print("No ESP32 found on USB. Is it a data cable, and is it ESP32 A?" if not found else
              f"More than one board on USB. Unplug ESP32 B, or say which one is A: make bench-setup PORT={found[0]}")
        return 1
    address = a.address or my_address()
    print(f"ESP32 on {found[0]}. This laptop is {address}" + (f" ({my_name()}.local)" if my_name() else "") + ". The board has to join the same Wi-Fi, on 2.4 GHz.")
    ssid = a.ssid or input("Wi-Fi name: ").strip()
    wpa = os.getenv("WIFI_PASSWORD") or getpass.getpass("Wi-Fi password: ")
    try:
        if talk(found[0], setup_line(ssid, wpa, address, my_name())):
            print("Saved. The board starts again and connects; the display then says `online` while `make bench` is running.")
            return 0
    except OtherSketch:
        print("This ESP32 runs Harsh's ControllerA. Nothing was sent to it. To listen to it: make bench-usb. Set-up is only for our own firmware (make bench-flash-a).")
        return 1
    except SerialException as e:
        print(f"The port cannot be opened ({e}). Close the serial monitor and try again.")
        return 1
    print("The board did not answer. Is this ESP32 A with the bench firmware on it? (make bench-flash-a)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
