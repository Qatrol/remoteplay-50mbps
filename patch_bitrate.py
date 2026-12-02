#!/usr/bin/env python3
"""
PS Remote Play 50 Mbps — bitrate patcher for Windows.

Finds the hard-coded default bitrate constant inside RpCtrlWrapper.dll
       mov dword ptr [esi+0x9C], 15000
and raises it to the requested value (default 50000 = 50 Mbps).

Works with PS Remote Play 5.x on Windows (the last branch that does not
validate the authenticity of a virtual DualShock 4).

Usage:
    python patch_bitrate.py                 # patch to 50 Mbps
    python patch_bitrate.py --bitrate 30000 # other value
    python patch_bitrate.py --check         # show current value, change nothing
    python patch_bitrate.py --restore       # restore the original dll
"""
from __future__ import annotations

import argparse
import os
import shutil
import struct
import sys

DEFAULT_DLL = r"C:\Program Files (x86)\Sony\PS Remote Play\RpCtrlWrapper.dll"

# mov dword ptr [esi+0x9C], imm32  (the struct default written at client start)
SIGNATURE = b"\xc7\x86\x9c\x00\x00\x00"
ORIGINAL_BITRATE = 15000


def find_value_offsets(data: bytes) -> list[int]:
    """Return file offsets of the imm32 that follows the signature."""
    offsets: list[int] = []
    start = 0
    while True:
        idx = data.find(SIGNATURE, start)
        if idx < 0:
            return offsets
        offsets.append(idx + len(SIGNATURE))
        start = idx + 1


def read_current(data: bytes, offset: int) -> int:
    return struct.unpack_from("<i", data, offset)[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Raise the default video bitrate of PS Remote Play.")
    parser.add_argument("--dll", default=DEFAULT_DLL, help="path to RpCtrlWrapper.dll")
    parser.add_argument("--bitrate", type=int, default=50000, help="target bitrate in kbps (default: 50000)")
    parser.add_argument("--check", action="store_true", help="only report the current value")
    parser.add_argument("--restore", action="store_true", help="restore RpCtrlWrapper.dll.orig")
    args = parser.parse_args()

    dll = os.path.abspath(args.dll)
    backup = dll + ".orig"

    if args.restore:
        if not os.path.exists(backup):
            print(f"[!] Backup not found: {backup}")
            return 1
        shutil.copy2(backup, dll)
        print(f"[+] Restored {dll} from backup")
        return 0

    if not os.path.exists(dll):
        print(f"[!] Not found: {dll}")
        print("    Install PS Remote Play or pass --dll <path>")
        return 1

    with open(dll, "rb") as fh:
        data = bytearray(fh.read())

    offsets = find_value_offsets(data)
    if not offsets:
        print("[!] Signature not found — this DLL version is not supported")
        return 2

    values = [read_current(data, off) for off in offsets]
    print(f"[i] Signature found at {len(offsets)} location(s): {values}")
    if ORIGINAL_BITRATE not in values:
        print(f"[i] Stock {ORIGINAL_BITRATE} kbps value not found - already patched or unsupported build")

    if args.check:
        return 0

    if not os.path.exists(backup):
        shutil.copy2(dll, backup)
        print(f"[+] Backup created: {backup}")

    for off in offsets:
        if read_current(data, off) == ORIGINAL_BITRATE:
            struct.pack_into("<i", data, off, args.bitrate)

    try:
        with open(dll, "wb") as fh:
            fh.write(data)
    except PermissionError:
        print("[!] Access denied. Close PS Remote Play and run as Administrator.")
        return 3

    print(f"[+] Bitrate patched: {ORIGINAL_BITRATE} -> {args.bitrate} kbps")
    print("    Close PS Remote Play and start it again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
