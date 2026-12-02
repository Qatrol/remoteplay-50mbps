"""
PS Remote Play Monitor — маленькое окно с текущим битрейтом, целевым значением,
статусом клиента и логом. Запускает клиент, следит за потоком, позволяет
перепатчить битрейт без ручных команд.

Запуск: pythonw rp_monitor.py
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

CLIENT = r"C:\Program Files (x86)\Sony\PS Remote Play\RemotePlay.exe"
DLL = r"C:\Program Files (x86)\Sony\PS Remote Play\RpCtrlWrapper.dll"
BACKUP = DLL + ".orig"
BITRATE_OFFSET = 0x47D74
POLL_MS = 1500


def read_bitrate_from_dll() -> int | None:
    try:
        with open(DLL, "rb") as fh:
            fh.seek(BITRATE_OFFSET)
            return struct.unpack("<i", fh.read(4))[0]
    except OSError:
        return None


def client_pid() -> int | None:
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-Process RemotePlay -ErrorAction SilentlyContinue | Select-Object -First 1).Id"],
        capture_output=True, text=True, creationflags=0x08000000,
    )
    try:
        return int(out.stdout.strip())
    except ValueError:
        return None


def adapter_mbps(seconds: float = 1.5) -> float | None:
    """Approximate stream bitrate by measuring the active adapter's RX rate."""
    cmd = (
        "$a=(Get-NetAdapter|Where-Object{$_.Status -eq 'Up'}|Select-Object -First 1).Name;"
        "$s1=Get-NetAdapterStatistics -Name $a;"
        f"Start-Sleep -Milliseconds {int(seconds*1000)};"
        "$s2=Get-NetAdapterStatistics -Name $a;"
        "[math]::Round(($s2.ReceivedBytes-$s1.ReceivedBytes)/1MB*8/"
        f"{seconds},1)"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                         capture_output=True, text=True, creationflags=0x08000000)
    try:
        return float(out.stdout.strip().replace(",", "."))
    except ValueError:
        return None


def toolbar_visible(pid: int) -> bool:
    u = ctypes.WinDLL("user32")
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    found = {"low": False}

    def cb(h, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid:
            buf = ctypes.create_unicode_buffer(128)
            u.GetWindowTextW(h, buf, 128)
            if buf.value == "LowQualityIcon" and u.IsWindowVisible(h):
                found["low"] = True
        return True

    u.EnumWindows(proc(cb), 0)
    return found["low"]


def patch_bitrate(value: int) -> tuple[bool, str]:
    if client_pid() is not None:
        return False, "Закрой Remote Play перед сменой битрейта."
    try:
        with open(DLL, "rb") as fh:
            data = bytearray(fh.read())
        if not os.path.exists(BACKUP):
            with open(BACKUP, "wb") as fh:
                fh.write(data)
        struct.pack_into("<i", data, BITRATE_OFFSET, value)
        with open(DLL, "wb") as fh:
            fh.write(data)
        return True, f"Битрейт выставлен: {value} кбит/с"
    except PermissionError:
        return False, "Нет доступа. Запусти монитор от администратора."
    except OSError as exc:
        return False, f"Ошибка: {exc}"


LIVE_JS = """
var m = Process.getModuleByName('RpCtrlWrapper.dll');
var fn = m.getExportByName('Function5');
var call = new NativeFunction(fn, 'int', ['int']);
var rc = call(VALUE);
send({ ok: true, rc: rc, addr: fn.toString() });
"""


def try_live_bitrate(value: int) -> tuple[bool, str]:
    """Call setbwspeed inside a running client, so the change applies mid-stream."""
    if client_pid() is None:
        return False, "клиент не запущен"
    try:
        import frida
    except ImportError:
        return False, "frida не установлена (pip install frida)"

    done = {"result": None}

    def on_message(msg, _data):
        payload = msg.get("payload")
        if isinstance(payload, dict) and payload.get("ok"):
            done["result"] = payload
        elif msg.get("type") == "error":
            done["result"] = {"error": msg.get("description", "unknown")}

    try:
        session = frida.attach("RemotePlay.exe")
        script = session.create_script(LIVE_JS.replace("VALUE", str(value)))
        script.on("message", on_message)
        script.load()
        for _ in range(20):
            if done["result"]:
                break
            time.sleep(0.1)
        session.detach()
    except Exception as exc:  # noqa: BLE001 - surface any frida failure to the UI
        return False, f"живое применение не удалось: {exc}"

    result = done["result"]
    if not result:
        return False, "живое применение: нет ответа от клиента"
    if result.get("error"):
        return False, f"живое применение: {result['error']}"
    return True, f"битрейт применён на лету: {value} кбит/с (rc={result.get('rc')})"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("PS Remote Play — Monitor")
        self.geometry("420x420")
        self.attributes("-topmost", True)
        self.resizable(False, False)

        self.pending_bitrate: int | None = None
        self.target_var = tk.StringVar(value="—")
        self.actual_var = tk.StringVar(value="—")
        self.status_var = tk.StringVar(value="Проверяю…")

        box = ttk.Frame(self, padding=12)
        box.pack(fill="both", expand=True)

        ttk.Label(box, text="PS Remote Play", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.status_label = ttk.Label(box, textvariable=self.status_var)
        self.status_label.pack(anchor="w", pady=(2, 10))

        grid = ttk.Frame(box)
        grid.pack(fill="x")
        ttk.Label(grid, text="Текущий поток:").grid(row=0, column=0, sticky="w")
        ttk.Label(grid, textvariable=self.actual_var, font=("Segoe UI", 11, "bold")).grid(row=0, column=1, sticky="e")
        ttk.Label(grid, text="Цель (в dll):").grid(row=1, column=0, sticky="w")
        ttk.Label(grid, textvariable=self.target_var).grid(row=1, column=1, sticky="e")
        grid.columnconfigure(0, weight=1)

        actions = ttk.Frame(box)
        actions.pack(fill="x", pady=10)
        tk.Button(actions, text="Запустить клиент", command=self.start_client).pack(side="left")
        tk.Button(actions, text="Закрыть клиент", command=self.stop_client).pack(side="left", padx=6)
        self.restart_btn = tk.Button(actions, text="Перезапуск", command=self.restart_client)
        self.restart_btn.pack(side="left")

        change = ttk.Frame(box)
        change.pack(fill="x", pady=(0, 10))
        ttk.Label(change, text="Битрейт, кбит/с:").pack(side="left")
        self.bitrate_entry = ttk.Entry(change, width=8)
        self.bitrate_entry.insert(0, "16000")
        self.bitrate_entry.pack(side="left", padx=6)
        ttk.Button(change, text="Применить", command=self.apply_bitrate).pack(side="left")

        ttk.Label(box, text="Лог").pack(anchor="w")
        self.log = tk.Text(box, height=10, state="disabled", wrap="word", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=(2, 0))

        self.after(200, self.refresh)
        self.log_line("Монитор запущен")
        if client_pid() is None:
            self.after(600, self.start_client)

    # --- actions -------------------------------------------------------
    def start_client(self) -> None:
        if client_pid() is None:
            subprocess.Popen([CLIENT], creationflags=0x08000000)
            self.log_line("Клиент запущен")
        else:
            self.log_line("Клиент уже запущен")

    def stop_client(self) -> None:
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-Process RemotePlay -ErrorAction SilentlyContinue | Stop-Process -Force"],
                       capture_output=True, creationflags=0x08000000)
        self.log_line("Клиент закрыт")

    def restart_client(self) -> None:
        pending = self.pending_bitrate
        self.restart_btn.configure(bg="SystemButtonFace", activebackground="SystemButtonFace")
        self.pending_bitrate = None
        self.stop_client()
        if pending is not None:
            time.sleep(2)
            ok, text = patch_bitrate(pending)
            self.log_line(text if ok else f"Не удалось записать битрейт: {text}")
        self.after(1500, self.start_client)
        self.log_line("Клиент перезапущен — подключись заново")

    def apply_bitrate(self) -> None:
        try:
            value = int(self.bitrate_entry.get().strip())
        except ValueError:
            messagebox.showerror("Ошибка", "Введите целое число")
            return
        if not 500 <= value <= 200000:
            messagebox.showerror("Ошибка", "Допустимый диапазон: 500–200000")
            return

        if client_pid() is not None:
            ok, text = try_live_bitrate(value)
            self.log_line(text)
            if not ok:
                messagebox.showwarning(
                    "Не вышло",
                    text + "\n\nНа лету не получилось. Закрой клиент и нажми «Применить» снова — "
                    "значение запишется в dll и применится при следующем запуске.",
                )
            return

        ok, text = patch_bitrate(value)
        self.log_line(text)
        if not ok:
            messagebox.showwarning("Не вышло", text)

    # --- loop ----------------------------------------------------------
    def log_line(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("[%H:%M:%S] ") + text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def refresh(self) -> None:
        def work() -> None:
            pid = client_pid()
            target = read_bitrate_from_dll()
            actual = adapter_mbps() if pid else None
            low = toolbar_visible(pid) if pid else False
            self.after(0, self.render, pid, target, actual, low)

        threading.Thread(target=work, daemon=True).start()
        self.after(POLL_MS * 2, self.refresh)

    def render(self, pid: int | None, target: int | None, actual: float | None, low: bool) -> None:
        if pid:
            self.status_var.set(f"Клиент работает (PID {pid})" + ("  ·  низкое качество!" if low else ""))
        else:
            self.status_var.set("Клиент не запущен")
        self.target_var.set(f"{target} кбит/с" if target else "не найден")
        if actual is None:
            self.actual_var.set("—")
        elif actual < 1.0:
            self.actual_var.set("нет потока")
        else:
            text = f"{actual:.1f} Мбит/с"
            if target:
                mbps_target = target / 1000
                if actual < mbps_target * 0.5:
                    text += "  ↓"
                elif actual >= mbps_target * 0.85:
                    text += "  ✓"
            self.actual_var.set(text)


if __name__ == "__main__":
    App().mainloop()
