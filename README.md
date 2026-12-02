# PS Remote Play · 50 Mbps

**Sony's PC client caps your stream at 15 Mbps and quietly drops it lower on every hiccup. This patch raises the ceiling to 50 Mbps — a single constant in one DLL, no drivers, no injectors, no anti-cheat games.**

![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-2ea44f)
![Tested on](https://img.shields.io/badge/tested%20on-5.5.0.08250-8b5cf6)

> **Use at your own risk.** This modifies a signed Sony binary. Keep the backup, and read the [disclaimer](#disclaimer) before you start.

---

## The problem

If you stream your PS5 to a PC, you know the drill: the picture looks fine for ten minutes, then a hiccup happens, and from that moment on everything is mushy — until you reconnect.

Two things cause it:

1. **PS Remote Play has no bitrate setting.** Sony's client negotiates quality automatically and never exposes a slider.
2. **The internal default is 15 Mbps.** That's roughly YouTube 1080p quality — not enough for a 1080p game with fast motion and fine detail.

There's a third problem specific to the newest branch: **9.x crashes** on a lot of machines (including ours — `0xc0000005` inside `runtime.dll`, reproducible even without connecting). That's why this guide pins **5.x**, the last branch that is both stable and does not validate the authenticity of a virtual DualShock 4.

## The fix

`RpCtrlWrapper.dll` — the native streaming engine behind the .NET shell — initialises its session config with a hard-coded value:

```asm
; RpCtrlWrapper.dll, file offset 0x47D66
C7 86 9C 00 00 00   MOV DWORD PTR [ESI+0x9C], 15000   ; 15 000 kbps
```

Patch those four bytes and the client asks the console for **50 000 kbps** instead:

```asm
C7 86 9C 00 00 00   MOV DWORD PTR [ESI+0x9C], 50000   ; 50 000 kbps
```

That's the whole trick. No packet interception, no TLS tricks, no external process — the client itself requests the higher ceiling on connection.

**Why not Frida / injection?** We tried. The client detects a debugger and simply refuses to connect. A file patch does not trigger that path.

## Before you start

| Requirement | Notes |
|---|---|
| **PS Remote Play 5.x** | Tested on `5.5.0.08250`. Versions 6.0+ reject virtual DualShock 4 controllers. 9.x crashes on many systems. |
| Windows 10 / 11 | Any edition |
| Python 3.9+ | Only for the patcher; the game itself needs no Python |
| Admin rights | `RpCtrlWrapper.dll` lives in `Program Files (x86)` |

If you're on 9.x and it crashes, grab 5.5 from the Wayback Machine:

```
https://web.archive.org/web/20221022135041id_/https://remoteplay.dl.playstation.net/remoteplay/module/win/RemotePlayInstaller_5.5.0.08250_Win32.msi
```

> The file arrives **gzip-compressed**. Rename it to `.gz`, unpack, then install the `.msi`.
>
> Sony force-updates the client on launch. To keep 5.5 working, patch its version to the current one with [remoteplay-version-patcher](https://github.com/xeropresence/remoteplay-version-patcher) — that's how this setup stays online without an update prompt.

## Install

1. **Close PS Remote Play** (the patcher can't write to a locked DLL).
2. Run the patcher **as Administrator**:

   ```powershell
   python patch_bitrate.py
   ```

   Expected output:

   ```
   [i] Signature found at 6 location(s): [0, 15000, -1, 1051372203, 1084926635, 1088631603]
   [+] Backup created: ...\RpCtrlWrapper.dll.orig
   [+] Bitrate patched: 15000 -> 50000 kbps
   ```

3. Start the client with **`run.bat`** — it launches Remote Play and the optional toolbar hider.

Verify at any time:

```powershell
python patch_bitrate.py --check
```

## Use a different bitrate

```powershell
python patch_bitrate.py --bitrate 30000
```

Practical range for a PS5 stream over the internet:

| Bitrate | Feel |
|---|---|
| 15 000 | Sony default, mushy in motion |
| 25 000 | noticeably sharper, safe on most connections |
| **50 000** | clean 1080p, wants a stable channel |
| 80 000+ | overkill, packet loss will bite back |

Higher is not automatically better: if your **downlink** can't carry it, you get stutter and the adaptive layer collapses to a few Mbps instead of blur. Watch the stream for a few minutes after changing.

**Measure first.** Remote Play video travels *to* your PC, so the number that matters is your **download** speed. A 50 Mbps setting on a 20 Mbps link performs worse than the 15 Mbps default: the client asks for more than the pipe can deliver, the server backs off, and the picture ends up mushier than stock. Pick a value around 80% of your measured download speed.

## Restore the original

```powershell
python patch_bitrate.py --restore
```

The patcher keeps `RpCtrlWrapper.dll.orig` next to the DLL.

## Bonus: hide the streaming toolbar

The client shows a control bar at the bottom of the screen every time you move the mouse. `hide-toolbar.ps1` hides that window (`StreamingToolBar`) in a background loop, so it never pops up mid-game.

`run.bat` starts it automatically. To run it on its own:

```powershell
powershell -ExecutionPolicy Bypass -File hide-toolbar.ps1
```

Stop it anytime — the toolbar comes back.

## Monitor (optional)

`rp_monitor.py` is a small always-on-top window that shows the live stream rate, the value baked into the DLL, and lets you change the target bitrate without touching the console:

- **Current stream** — measured from the active network adapter (approximate, but matches what the client receives)
- **Target (in dll)** — the value the client will request on the next connection
- **Apply** — writes the new value into `RpCtrlWrapper.dll`; if the client is running, the change is queued and the **Restart** button lights up
- **Restart** — closes the client, writes the queued value, starts the client again; the highlight goes away
- **Log** — timestamped actions and warnings (low-quality icon, stream drops)

Run it with:

```powershell
pythonw rp_monitor.py
```

It starts PS Remote Play automatically if it is not running.

> **About changing bitrate mid-stream:** the PS5 negotiates video bitrate once, on connection. We tested calling the internal `setbwspeed` on a live session — the call succeeds (`rc=0`) but the stream does not change, because the server does not renegotiate during streaming. That is a protocol limit, not a client limitation. The monitor therefore applies a new value on the next connection.

## FAQ

**Does this work on PS4?**
The DLL and the constant are the same; the guide was tested with a PS5. PS4 streams are capped lower by the console itself, so expect less benefit.

**Will Sony ban me?**
This changes a local client constant. It doesn't touch the console, the PSN account, or the protocol beyond the bitrate field. That said, nothing here is endorsed by Sony — see the disclaimer.

**The image is still blurry after a while.**
That's the adaptive layer reacting to real packet loss. Raise the bitrate only as high as your connection can sustain, and use a wired link on both ends where possible.

**Can I use chiaki-ng instead?**
Yes, and it has a native bitrate slider. It requires one local registration with the console (PIN), which is not always possible if the console lives on another network. This patch exists for exactly that case: Sony's client, remote connection, higher ceiling.

**The client won't start after patching.**
Restore the backup (`--restore`). If it still fails, the build differs from the tested one — open an issue with your DLL version.

## Links

- [remoteplay-version-patcher](https://github.com/xeropresence/remoteplay-version-patcher) — keeps an old client from force-updating
- [chiaki-ng](https://github.com/streetpea/chiaki-ng) — open-source alternative with a manual bitrate
- [ViGEmBus](https://github.com/nefarius/ViGEmBus) — virtual gamepad bus (needed for controller emulation, not for this patch)
- [DualShock4-emulator](https://github.com/r57zone/DualShock4-emulator) — keyboard/mouse to virtual DS4, works on 5.x
- [PS5 Portal High Bitrate](https://github.com/atameric/ps5-portal-high-bitrate) — a different approach for the Portal handheld

## Disclaimer

This project is not affiliated with, endorsed by, or supported by Sony Interactive Entertainment. It modifies a locally installed, signed binary for personal use. Back up the original file, expect that any client update may overwrite the patch, and don't redistribute Sony's binaries. MIT licensed — the scripts, not the client.

---

## По-русски, коротко

Sony-клиент режет поток до **15 Мбит** и не даёт это поменять. В `RpCtrlWrapper.dll` есть константа `mov [esi+0x9C], 15000` — патчим её на `50000`, и клиент сам просит у консоли 50 Мбит.

1. Закрой Remote Play.
2. `python patch_bitrate.py` от админа.
3. Запускай через `run.bat`.

Вернуть как было: `python patch_bitrate.py --restore`. Бэкап `RpCtrlWrapper.dll.orig` создаётся автоматически.

Frida и инъекции **не работают** — клиент видит отладчик и не подключается. Только патч файла.
