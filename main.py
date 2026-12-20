from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import date, datetime, timedelta
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog
from typing import Any, Optional
import uuid
import wave

import customtkinter as ctk
import pystray
from PIL import Image, ImageDraw

IS_WIN = sys.platform == "win32"

winreg: Any = None
winsound: Any = None
USER32: Any = None
KERNEL32: Any = None

if IS_WIN:
    import winreg as _winreg
    import winsound as _winsound

    winreg = _winreg
    winsound = _winsound

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
GA_ROOT = 2

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_L = 0x4C
VK_F8 = 0x77
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = r"Local\AlarmaRecordatorios_SingleInstance_v1"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_APPROVED_PATH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
APP_REG_NAME = "AlarmaRecordatorios"

if IS_WIN:
    USER32 = ctypes.windll.user32
    USER32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    USER32.GetAncestor.restype = wintypes.HWND
    USER32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    USER32.GetWindowLongW.restype = ctypes.c_long
    USER32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    USER32.SetWindowLongW.restype = ctypes.c_long
    USER32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    USER32.SetWindowPos.restype = wintypes.BOOL
    USER32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    USER32.RegisterHotKey.restype = wintypes.BOOL
    USER32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    USER32.UnregisterHotKey.restype = wintypes.BOOL
    USER32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    USER32.PeekMessageW.restype = wintypes.BOOL

    KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    KERNEL32.CreateMutexW.restype = wintypes.HANDLE
    KERNEL32.CloseHandle.argtypes = [wintypes.HANDLE]
    KERNEL32.CloseHandle.restype = wintypes.BOOL

BG_BAR = "#070E1A"
BG_BODY = "#0A1424"
BG_CARD = "#0F1E34"
BG_CARD_ALT = "#142845"
BG_INPUT = "#0C182B"
BG_ALERT = "#2A1020"
BORDER_IDLE = "#1E3A5F"
BORDER_ACTIVE = "#38BDF8"
BORDER_LOCK = "#334155"
BORDER_ALERT = "#E11D48"

TEXT_MAIN = "#DCE8F7"
TEXT_DIM = "#6E89AD"
TEXT_LOCK = "#8CA3BF"
TEXT_CYAN = "#7DD3FC"
TEXT_WARN = "#FB7185"
TEXT_OK = "#5EEAD4"

BTN_BG = "#12243E"
BTN_HOVER = "#1C3860"
ACCENT = "#1D4ED8"
ACCENT_HOVER = "#2563EB"
OK_BG = "#0F3A42"
OK_HOVER = "#15525E"
DEL_BG = "#341425"
DEL_HOVER = "#4C1D35"

FONT_UI = "Segoe UI"
FONT_MONO = "Consolas"
WIDGET_W = 356
BAR_H = 32

DEFAULT_CONFIG: dict[str, Any] = {
    "x": None,
    "y": None,
    "alpha_active": 0.84,
    "alpha_locked": 0.50,
    "collapsed": False,
    "body_locked": False,
    "sound_enabled": True,
    "sound_mode": "BEEP",
    "wav_path": "",
    "repeat_alert_sec": 4,
    "position_preset": "INF-DER",
    "autostart": False,
}


def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


DATA_PATH = os.path.join(get_app_dir(), "alarmas_data.json")

def build_tray_icon() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, size - 4, size - 4), fill="#0F1E34", outline="#38BDF8", width=4)
    draw.ellipse((20, 20, size - 20, size - 20), fill="#38BDF8")
    return img

def get_wav_duration(path: str) -> Optional[float]:
    if not path or not os.path.isfile(path):
        return None
    try:
        with wave.open(path, "rb") as wf:
            rate = wf.getframerate()
            frames = wf.getnframes()
            if rate <= 0:
                return None
            return max(0.1, frames / float(rate))
    except (OSError, EOFError, wave.Error):
        return None


def build_autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}"'
    py_exe = os.path.abspath(sys.executable)
    py_dir = os.path.dirname(py_exe)
    pyw_exe = os.path.join(py_dir, "pythonw.exe")
    runner = pyw_exe if os.path.exists(pyw_exe) else py_exe
    script = os.path.abspath(__file__)
    return f'"{runner}" "{script}"'


def read_autostart_value() -> Optional[str]:
    if not IS_WIN or winreg is None:
        return None
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_REG_PATH,
            0,
            winreg.KEY_READ,
        ) as key:
            value, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            txt = str(value).strip()
            return txt if txt else None
    except OSError:
        return None


def is_startup_approved_disabled() -> bool:
    if not IS_WIN or winreg is None:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_APPROVED_PATH,
            0,
            winreg.KEY_READ,
        ) as key:
            data, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            if isinstance(data, (bytes, bytearray)) and len(data) > 0:
                return (data[0] & 1) == 1
    except OSError:
        pass
    return False


def set_autostart(enabled: bool) -> bool:
    if not IS_WIN or winreg is None:
        return False
    try:
        if enabled:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                RUN_REG_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(
                    key,
                    APP_REG_NAME,
                    0,
                    winreg.REG_SZ,
                    build_autostart_command(),
                )
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    RUN_APPROVED_PATH,
                    0,
                    winreg.KEY_SET_VALUE,
                ) as app_key:
                    winreg.DeleteValue(app_key, APP_REG_NAME)
            except OSError:
                pass
        else:
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    RUN_REG_PATH,
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    winreg.DeleteValue(key, APP_REG_NAME)
            except FileNotFoundError:
                pass
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    RUN_APPROVED_PATH,
                    0,
                    winreg.KEY_SET_VALUE,
                ) as app_key:
                    winreg.DeleteValue(app_key, APP_REG_NAME)
            except OSError:
                pass
        return True
    except OSError:
        return False


def acquire_single_instance() -> tuple[bool, int]:
    if not IS_WIN or KERNEL32 is None:
        return (True, 0)
    handle = KERNEL32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return (True, 0)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        KERNEL32.CloseHandle(handle)
        return (False, 0)
    return (True, int(handle))


def release_single_instance(handle: int) -> None:
    if IS_WIN and KERNEL32 is not None and handle:
        KERNEL32.CloseHandle(handle)


def get_win_hwnd(window: tk.Misc) -> int:
    if not IS_WIN or USER32 is None:
        return 0
    raw = int(window.winfo_id())
    root = USER32.GetAncestor(raw, GA_ROOT)
    return int(root) if root else raw


def apply_win32_exstyle(window: tk.Tk | tk.Toplevel, click_through: bool, alpha: float) -> None:
    clamped = max(0.18, min(1.0, alpha))
    if IS_WIN:
        try:
            window.attributes("-toolwindow", True)
        except tk.TclError:
            pass
    window.attributes("-alpha", clamped)
    if IS_WIN and USER32 is not None:
        hwnd = get_win_hwnd(window)
        if hwnd:
            style = int(USER32.GetWindowLongW(hwnd, GWL_EXSTYLE))
            new_style = style | WS_EX_LAYERED
            if click_through:
                new_style |= WS_EX_TRANSPARENT
            else:
                new_style &= ~WS_EX_TRANSPARENT
            if new_style != style:
                USER32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)


def format_countdown(seconds: float) -> str:
    if seconds <= 0:
        return "00:00"
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}D {hours:02d}H"
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def truncate_text(text: str, limit: int = 24) -> str:
    clean = " ".join(text.strip().split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3] + "..."


def parse_iso(value: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return None


def compute_next_target(alarm: dict[str, Any], now: datetime) -> datetime:
    rep = str(alarm.get("repetir", "UNICA"))
    if rep == "INTERVALO":
        mins = max(1, int(alarm.get("intervalo_min", 30)))
        return (now + timedelta(minutes=mins)).replace(microsecond=0)

    hhmm = str(alarm.get("base_hhmm", ""))
    target_old = parse_iso(str(alarm.get("target_iso", "")))
    if len(hhmm) == 5 and ":" in hhmm:
        parts = hhmm.split(":")
        h, m = int(parts[0]), int(parts[1])
    elif target_old is not None:
        h, m = target_old.hour, target_old.minute
    else:
        return (now + timedelta(minutes=10)).replace(microsecond=0)

    candidate = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    if rep == "LUN-VIE":
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
    return candidate


def repeat_tag(alarm: dict[str, Any]) -> str:
    rep = str(alarm.get("repetir", "UNICA"))
    if rep == "INTERVALO":
        return f"C/{int(alarm.get('intervalo_min', 30))}M"
    return rep


class DataStore:
    def __init__(self, path: str) -> None:
        self.path = path
        self.config: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.alarms: list[dict[str, Any]] = []
        self.last_ok = True
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.path):
            self.save()
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                loaded_cfg = raw.get("config", {})
                if isinstance(loaded_cfg, dict):
                    merged = dict(DEFAULT_CONFIG)
                    merged.update(loaded_cfg)
                    if merged.get("sound_mode") not in ("BEEP", "WAV"):
                        merged["sound_mode"] = "BEEP"
                    self.config = merged
                loaded_alarms = raw.get("alarmas", [])
                if isinstance(loaded_alarms, list):
                    self.alarms = [a for a in loaded_alarms if isinstance(a, dict) and "id" in a]
            self.last_ok = True
        except (OSError, json.JSONDecodeError):
            self.last_ok = False

    def save(self) -> bool:
        payload = {"config": self.config, "alarmas": self.alarms}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            self.last_ok = True
            return True
        except OSError:
            self.last_ok = False
            return False


class AlarmDialog(ctk.CTkToplevel):
    def __init__(self, app: "ReminderApp", alarm: Optional[dict[str, Any]] = None) -> None:
        super().__init__(app)
        self.app = app
        self.editing_id: Optional[str] = str(alarm["id"]) if alarm is not None else None
        self._orig_target_dt: Optional[datetime] = (
            parse_iso(str(alarm.get("target_iso", ""))) if alarm is not None else None
        )
        self._orig_mode = (
            "TIMER" if (alarm is not None and alarm.get("modo") == "TIMER") else "HORA"
        )
        self._orig_min_txt = "15"

        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color=BG_BODY)

        outer = ctk.CTkFrame(
            self,
            fg_color=BG_BODY,
            border_width=1,
            border_color=BORDER_ACTIVE,
            corner_radius=5,
        )
        outer.pack(fill="both", expand=True)

        header = ctk.CTkFrame(outer, fg_color=BG_BAR, height=26, corner_radius=0)
        header.pack(fill="x", padx=1, pady=(1, 4))
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="EDITAR ALARMA" if self.editing_id is not None else "NUEVA ALARMA",
            font=(FONT_MONO, 11, "bold"),
            text_color=TEXT_MAIN,
            height=18,
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            header,
            text="×",
            width=22,
            height=20,
            corner_radius=3,
            fg_color="transparent",
            hover_color=DEL_BG,
            text_color=TEXT_DIM,
            font=(FONT_UI, 12, "bold"),
            command=self.close_self,
        ).pack(side="right", padx=3)

        body = ctk.CTkFrame(outer, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        ctk.CTkLabel(
            body,
            text="TAREA",
            font=(FONT_MONO, 9, "bold"),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        self.title_entry = ctk.CTkEntry(
            body,
            height=28,
            corner_radius=4,
            fg_color=BG_INPUT,
            border_color=BORDER_IDLE,
            border_width=1,
            text_color=TEXT_MAIN,
            placeholder_text="DESCRIPCION",
            placeholder_text_color="#476182",
            font=(FONT_UI, 11),
        )
        if alarm is not None:
            self.title_entry.insert(0, str(alarm.get("titulo", "")))
        self.title_entry.pack(fill="x", pady=(2, 6))

        now = datetime.now().replace(microsecond=0)
        default_dt = (now + timedelta(minutes=10)).replace(second=0, microsecond=0)
        prefill_dt = self._orig_target_dt if self._orig_target_dt is not None else default_dt

        if alarm is not None and self._orig_target_dt is not None:
            rem_secs = (self._orig_target_dt - now).total_seconds()
            if rem_secs > 0:
                mins_val = rem_secs / 60.0
                if rem_secs >= 60 and abs(mins_val - round(mins_val)) < 0.05:
                    self._orig_min_txt = str(max(1, int(round(mins_val))))
                else:
                    self._orig_min_txt = f"{max(0.1, round(mins_val, 1)):.1f}"

        initial_mode = self._orig_mode if alarm is not None else "HORA"
        self.mode_var = ctk.StringVar(value=initial_mode)
        self.mode_seg = ctk.CTkSegmentedButton(
            body,
            values=["HORA", "TIMER"],
            variable=self.mode_var,
            height=24,
            corner_radius=4,
            fg_color=BG_INPUT,
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            unselected_color=BG_CARD,
            unselected_hover_color=BG_CARD_ALT,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10, "bold"),
            command=self._on_mode_change,
        )
        self.mode_seg.pack(fill="x", pady=(0, 6))

        self.mode_container = ctk.CTkFrame(body, fg_color="transparent")
        self.mode_container.pack(fill="x", pady=(0, 6))

        self.hora_frame = ctk.CTkFrame(self.mode_container, fg_color="transparent")
        self.hora_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            self.hora_frame,
            text="FECHA (YYYY-MM-DD)",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).grid(row=0, column=0, sticky="w", padx=(0, 4))
        ctk.CTkLabel(
            self.hora_frame,
            text="HORA (HH:MM)",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).grid(row=0, column=1, sticky="w", padx=(4, 0))

        self.date_entry = ctk.CTkEntry(
            self.hora_frame,
            height=26,
            corner_radius=4,
            fg_color=BG_INPUT,
            border_color=BORDER_IDLE,
            border_width=1,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 11),
        )
        self.date_entry.insert(0, prefill_dt.strftime("%Y-%m-%d"))
        self.date_entry.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(2, 0))

        self.time_entry = ctk.CTkEntry(
            self.hora_frame,
            height=26,
            corner_radius=4,
            fg_color=BG_INPUT,
            border_color=BORDER_IDLE,
            border_width=1,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 11),
        )
        self.time_entry.insert(0, prefill_dt.strftime("%H:%M"))
        self.time_entry.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(2, 0))

        self.timer_frame = ctk.CTkFrame(self.mode_container, fg_color="transparent")
        ctk.CTkLabel(
            self.timer_frame,
            text="MINUTOS",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        timer_row = ctk.CTkFrame(self.timer_frame, fg_color="transparent")
        timer_row.pack(fill="x", pady=(2, 0))

        self.min_entry = ctk.CTkEntry(
            timer_row,
            width=72,
            height=26,
            corner_radius=4,
            fg_color=BG_INPUT,
            border_color=BORDER_IDLE,
            border_width=1,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 11),
        )
        self.min_entry.insert(0, self._orig_min_txt)
        self.min_entry.pack(side="left", padx=(0, 6))

        for preset in (5, 15, 30, 60):
            ctk.CTkButton(
                timer_row,
                text=f"{preset}M",
                width=42,
                height=26,
                corner_radius=4,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=TEXT_CYAN,
                font=(FONT_MONO, 10, "bold"),
                command=lambda p=preset: self._set_preset_min(p),
            ).pack(side="left", padx=2)

        if initial_mode == "HORA":
            self.hora_frame.pack(fill="x")
        else:
            self.timer_frame.pack(fill="x")

        rep_row = ctk.CTkFrame(body, fg_color="transparent")
        rep_row.pack(fill="x", pady=(0, 6))

        rep_left = ctk.CTkFrame(rep_row, fg_color="transparent")
        rep_left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            rep_left,
            text="REPETICION",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        init_rep = str(alarm.get("repetir", "UNICA")) if alarm is not None else "UNICA"
        if init_rep not in ("UNICA", "DIARIA", "LUN-VIE", "INTERVALO"):
            init_rep = "UNICA"
        self.repeat_var = ctk.StringVar(value=init_rep)
        self.repeat_menu = ctk.CTkOptionMenu(
            rep_left,
            values=["UNICA", "DIARIA", "LUN-VIE", "INTERVALO"],
            variable=self.repeat_var,
            height=26,
            corner_radius=4,
            fg_color=BG_INPUT,
            button_color=BTN_BG,
            button_hover_color=BTN_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=BG_CARD_ALT,
            dropdown_text_color=TEXT_MAIN,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10),
            command=self._on_repeat_change,
        )
        self.repeat_menu.pack(fill="x", pady=(2, 0))

        self.int_frame = ctk.CTkFrame(rep_row, fg_color="transparent", width=88)
        ctk.CTkLabel(
            self.int_frame,
            text="CADA (MIN)",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")
        self.int_entry = ctk.CTkEntry(
            self.int_frame,
            width=82,
            height=26,
            corner_radius=4,
            fg_color=BG_INPUT,
            border_color=BORDER_IDLE,
            border_width=1,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 11),
        )
        init_int = max(1, int(alarm.get("intervalo_min", 30))) if alarm is not None else 30
        self.int_entry.insert(0, str(init_int))
        self.int_entry.pack(pady=(2, 0))

        if init_rep == "INTERVALO":
            self.int_frame.pack(side="right", padx=(8, 0))

        init_insist = bool(alarm.get("insistente", True)) if alarm is not None else True
        self.insist_var = ctk.BooleanVar(value=init_insist)
        ctk.CTkCheckBox(
            body,
            text="ALERTA INSISTENTE",
            variable=self.insist_var,
            checkbox_width=16,
            checkbox_height=16,
            corner_radius=3,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            border_color=BORDER_IDLE,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10),
        ).pack(anchor="w", pady=(0, 4))

        self.err_label = ctk.CTkLabel(
            body,
            text="",
            font=(FONT_MONO, 9, "bold"),
            text_color=TEXT_WARN,
            height=14,
        )
        self.err_label.pack(anchor="w", pady=(0, 4))

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        actions.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            actions,
            text="CANCELAR",
            height=28,
            corner_radius=4,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_DIM,
            font=(FONT_MONO, 10, "bold"),
            command=self.close_self,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ctk.CTkButton(
            actions,
            text="ACTUALIZAR" if self.editing_id is not None else "GUARDAR",
            height=28,
            corner_radius=4,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10, "bold"),
            command=self._save,
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        self.bind("<Escape>", lambda _e: self.close_self())
        self.bind("<Return>", lambda _e: self._save())

        self.update_idletasks()
        self.position_near_app()
        self.deiconify()
        apply_win32_exstyle(self, False, 0.96)
        self.after(60, self._focus_title)

    def _focus_title(self) -> None:
        if self.winfo_exists():
            self.focus_force()
            self.title_entry.focus_set()

    def _set_preset_min(self, mins: int) -> None:
        self.min_entry.delete(0, "end")
        self.min_entry.insert(0, str(mins))

    def _on_mode_change(self, val: str) -> None:
        self.hora_frame.pack_forget()
        self.timer_frame.pack_forget()
        if val == "HORA":
            self.hora_frame.pack(fill="x")
        else:
            self.timer_frame.pack(fill="x")

    def _on_repeat_change(self, val: str) -> None:
        if val == "INTERVALO":
            self.int_frame.pack(side="right", padx=(8, 0))
        else:
            self.int_frame.pack_forget()

    def position_near_app(self) -> None:
        self.update_idletasks()
        h = self.winfo_reqheight()
        w = WIDGET_W
        bar_x = self.app.winfo_x()
        bar_y = self.app.winfo_y()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        target_x = max(4, min(bar_x, screen_w - w - 4))
        target_y = bar_y - h - 6
        if target_y < 10:
            target_y = bar_y + self.app.winfo_height() + self.app.body_visible_height() + 8
        if target_y + h > screen_h - 48:
            target_y = max(10, screen_h - h - 54)
        self.geometry(f"{w}x{h}+{target_x}+{target_y}")

    def _save(self) -> None:
        titulo = " ".join(self.title_entry.get().strip().split())
        if not titulo:
            self.err_label.configure(text="ERROR: TAREA REQUERIDA")
            return

        now = datetime.now().replace(microsecond=0)
        modo = self.mode_var.get()
        repetir = self.repeat_var.get()
        intervalo_min = 30

        if repetir == "INTERVALO":
            try:
                intervalo_min = int(self.int_entry.get().strip())
            except ValueError:
                self.err_label.configure(text="ERROR: INTERVALO INVALIDO")
                return
            if intervalo_min < 1:
                self.err_label.configure(text="ERROR: INTERVALO >= 1")
                return

        if modo == "TIMER":
            min_txt = self.min_entry.get().strip()
            if (
                self.editing_id is not None
                and self._orig_mode == "TIMER"
                and min_txt == self._orig_min_txt
                and self._orig_target_dt is not None
                and self._orig_target_dt > now
            ):
                target = self._orig_target_dt
                base_hhmm = target.strftime("%H:%M")
            else:
                try:
                    mins = float(min_txt.replace(",", "."))
                except ValueError:
                    self.err_label.configure(text="ERROR: MINUTOS INVALIDOS")
                    return
                if mins <= 0:
                    self.err_label.configure(text="ERROR: MINUTOS > 0")
                    return
                target = (now + timedelta(seconds=int(round(mins * 60)))).replace(microsecond=0)
                base_hhmm = target.strftime("%H:%M")
        else:
            fecha_txt = self.date_entry.get().strip()
            hora_txt = self.time_entry.get().strip()
            try:
                d_val = date.fromisoformat(fecha_txt)
                parts = hora_txt.split(":")
                if len(parts) != 2:
                    raise ValueError
                h_val, m_val = int(parts[0]), int(parts[1])
                if not (0 <= h_val <= 23 and 0 <= m_val <= 59):
                    raise ValueError
                target = datetime(d_val.year, d_val.month, d_val.day, h_val, m_val, 0)
            except ValueError:
                self.err_label.configure(text="ERROR: FECHA/HORA INVALIDA")
                return
            base_hhmm = f"{h_val:02d}:{m_val:02d}"
            if target <= now:
                if repetir == "UNICA":
                    self.err_label.configure(text="ERROR: FECHA/HORA PASADA")
                    return
                if repetir == "INTERVALO":
                    target = (now + timedelta(minutes=intervalo_min)).replace(microsecond=0)
                else:
                    target = compute_next_target(
                        {"repetir": repetir, "base_hhmm": base_hhmm, "intervalo_min": intervalo_min},
                        now,
                    )

        fields: dict[str, Any] = {
            "titulo": titulo,
            "target_iso": target.isoformat(timespec="seconds"),
            "base_hhmm": base_hhmm,
            "modo": modo,
            "repetir": repetir,
            "intervalo_min": intervalo_min,
            "insistente": bool(self.insist_var.get()),
        }

        if self.editing_id is not None:
            self.app.update_alarm(self.editing_id, fields)
        else:
            alarm: dict[str, Any] = {
                "id": uuid.uuid4().hex[:10],
                **fields,
                "estado": "ACTIVA",
                "creada_iso": now.isoformat(timespec="seconds"),
            }
            self.app.add_alarm(alarm)
        self.close_self()

    def close_self(self) -> None:
        self.app.add_win = None
        if self.winfo_exists():
            self.destroy()


class ConfigDialog(ctk.CTkToplevel):
    def __init__(self, app: "ReminderApp") -> None:
        super().__init__(app)
        self.app = app
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color=BG_BODY)

        outer = ctk.CTkFrame(
            self,
            fg_color=BG_BODY,
            border_width=1,
            border_color=BORDER_ACTIVE,
            corner_radius=5,
        )
        outer.pack(fill="both", expand=True)

        header = ctk.CTkFrame(outer, fg_color=BG_BAR, height=26, corner_radius=0)
        header.pack(fill="x", padx=1, pady=(1, 4))
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="CONFIGURACION",
            font=(FONT_MONO, 11, "bold"),
            text_color=TEXT_MAIN,
            height=18,
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            header,
            text="×",
            width=22,
            height=20,
            corner_radius=3,
            fg_color="transparent",
            hover_color=DEL_BG,
            text_color=TEXT_DIM,
            font=(FONT_UI, 12, "bold"),
            command=self.close_self,
        ).pack(side="right", padx=3)

        body = ctk.CTkFrame(outer, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        cfg = self.app.store.config
        act_pct = max(35, min(100, int(round(float(cfg["alpha_active"]) * 100))))
        lck_pct = max(20, min(90, int(round(float(cfg["alpha_locked"]) * 100))))

        self.act_lbl = ctk.CTkLabel(
            body,
            text=f"OPACIDAD ACTIVA: {act_pct}%",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        )
        self.act_lbl.pack(anchor="w")

        self.act_slider = ctk.CTkSlider(
            body,
            from_=35,
            to=100,
            number_of_steps=65,
            height=14,
            fg_color=BG_CARD,
            progress_color=ACCENT,
            button_color=TEXT_CYAN,
            button_hover_color=TEXT_MAIN,
            command=self._on_alpha_active,
        )
        self.act_slider.set(act_pct)
        self.act_slider.pack(fill="x", pady=(2, 6))

        self.lck_lbl = ctk.CTkLabel(
            body,
            text=f"OPACIDAD BLOQ: {lck_pct}%",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        )
        self.lck_lbl.pack(anchor="w")

        self.lck_slider = ctk.CTkSlider(
            body,
            from_=20,
            to=90,
            number_of_steps=70,
            height=14,
            fg_color=BG_CARD,
            progress_color="#3B82F6",
            button_color=TEXT_LOCK,
            button_hover_color=TEXT_MAIN,
            command=self._on_alpha_locked,
        )
        self.lck_slider.set(lck_pct)
        self.lck_slider.pack(fill="x", pady=(2, 8))

        snd_row = ctk.CTkFrame(body, fg_color="transparent")
        snd_row.pack(fill="x", pady=(0, 6))

        self.snd_var = ctk.BooleanVar(value=bool(cfg["sound_enabled"]))
        ctk.CTkSwitch(
            snd_row,
            text="SONIDO",
            variable=self.snd_var,
            switch_width=32,
            switch_height=16,
            fg_color=BG_CARD,
            progress_color=ACCENT,
            button_color=TEXT_MAIN,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10, "bold"),
            command=self._on_sound_toggle,
        ).pack(side="left")

        ctk.CTkButton(
            snd_row,
            text="■",
            width=26,
            height=22,
            corner_radius=4,
            fg_color=DEL_BG,
            hover_color=DEL_HOVER,
            text_color=TEXT_WARN,
            font=(FONT_MONO, 9, "bold"),
            command=self.app.stop_audio,
        ).pack(side="right", padx=(3, 0))

        ctk.CTkButton(
            snd_row,
            text="PROBAR",
            width=66,
            height=22,
            corner_radius=4,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_CYAN,
            font=(FONT_MONO, 9, "bold"),
            command=self.app.test_audio,
        ).pack(side="right")

        ctk.CTkLabel(
            body,
            text="AUDIO ALERTA",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        init_audio = "WAV" if cfg.get("sound_mode") == "WAV" else "BEEP"
        self.audio_mode_var = ctk.StringVar(value=init_audio)
        self.audio_seg = ctk.CTkSegmentedButton(
            body,
            values=["BEEP", "WAV"],
            variable=self.audio_mode_var,
            height=22,
            corner_radius=4,
            fg_color=BG_INPUT,
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            unselected_color=BG_CARD,
            unselected_hover_color=BG_CARD_ALT,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 9, "bold"),
            command=self._on_audio_mode,
        )
        self.audio_seg.pack(fill="x", pady=(2, 4))

        wav_row = ctk.CTkFrame(body, fg_color="transparent")
        wav_row.pack(fill="x", pady=(0, 6))

        self.wav_lbl = ctk.CTkLabel(
            wav_row,
            text="SIN WAV",
            font=(FONT_MONO, 8, "bold"),
            text_color=TEXT_DIM,
            height=20,
            anchor="w",
        )
        self.wav_lbl.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.wav_clear_btn = ctk.CTkButton(
            wav_row,
            text="×",
            width=22,
            height=22,
            corner_radius=4,
            fg_color=DEL_BG,
            hover_color=DEL_HOVER,
            text_color=TEXT_WARN,
            font=(FONT_MONO, 10, "bold"),
            command=self._clear_wav,
        )
        self.wav_clear_btn.pack(side="right", padx=(3, 0))

        self.load_wav_btn = ctk.CTkButton(
            wav_row,
            text="CARGAR",
            width=62,
            height=22,
            corner_radius=4,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_CYAN,
            font=(FONT_MONO, 8, "bold"),
            command=self._pick_wav,
        )
        self.load_wav_btn.pack(side="right")

        if not IS_WIN:
            self.audio_seg.configure(state="disabled")
            self.load_wav_btn.configure(state="disabled")
            self.wav_clear_btn.configure(state="disabled")

        self._refresh_wav_ui()

        auto_row = ctk.CTkFrame(body, fg_color="transparent")
        auto_row.pack(fill="x", pady=(0, 6))

        auto_enabled, auto_tag, auto_diff = self.app.get_autostart_status()
        self.auto_var = ctk.BooleanVar(value=auto_enabled)
        self.auto_switch = ctk.CTkSwitch(
            auto_row,
            text="INICIO WIN11",
            variable=self.auto_var,
            switch_width=32,
            switch_height=16,
            fg_color=BG_CARD,
            progress_color=ACCENT,
            button_color=TEXT_MAIN,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 10, "bold"),
            command=self._on_autostart_toggle,
        )
        self.auto_switch.pack(side="left")
        if not IS_WIN:
            self.auto_switch.configure(state="disabled")

        self.auto_state_lbl = ctk.CTkLabel(
            auto_row,
            text=auto_tag,
            font=(FONT_MONO, 8, "bold"),
            text_color=self._autostart_color(auto_enabled, auto_tag, auto_diff),
            height=16,
        )
        self.auto_state_lbl.pack(side="right", padx=(4, 0))

        self.auto_sync_btn = ctk.CTkButton(
            auto_row,
            text="SYNC",
            width=46,
            height=20,
            corner_radius=4,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_CYAN,
            font=(FONT_MONO, 8, "bold"),
            command=self._on_autostart_sync,
        )
        if auto_diff:
            self.auto_sync_btn.pack(side="right", padx=(4, 4))

        ctk.CTkLabel(
            body,
            text="REPETICION ALERTA",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        cur_rep = f"{int(cfg['repeat_alert_sec'])}S"
        if cur_rep not in ("3S", "5S", "10S", "30S"):
            cur_rep = "5S"
        self.rep_var = ctk.StringVar(value=cur_rep)
        ctk.CTkSegmentedButton(
            body,
            values=["3S", "5S", "10S", "30S"],
            variable=self.rep_var,
            height=22,
            corner_radius=4,
            fg_color=BG_INPUT,
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            unselected_color=BG_CARD,
            unselected_hover_color=BG_CARD_ALT,
            text_color=TEXT_MAIN,
            font=(FONT_MONO, 9, "bold"),
            command=self._on_repeat_sec,
        ).pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(
            body,
            text="POSICION",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        pos_grid = ctk.CTkFrame(body, fg_color="transparent")
        pos_grid.pack(fill="x", pady=(2, 8))
        pos_grid.grid_columnconfigure((0, 1), weight=1)

        presets = [("SUP-IZQ", 0, 0), ("SUP-DER", 0, 1), ("INF-IZQ", 1, 0), ("INF-DER", 1, 1)]
        for name, r, c in presets:
            ctk.CTkButton(
                pos_grid,
                text=name,
                height=24,
                corner_radius=4,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=TEXT_MAIN,
                font=(FONT_MONO, 9, "bold"),
                command=lambda n=name: self.app.apply_position_preset(n),
            ).grid(row=r, column=c, sticky="ew", padx=2, pady=2)

        util_row = ctk.CTkFrame(body, fg_color="transparent")
        util_row.pack(fill="x", pady=(0, 4))
        util_row.grid_columnconfigure((0, 1), weight=1)

        self.hist_btn = ctk.CTkButton(
            util_row,
            text="VER ACTIVAS" if self.app.show_history else "HISTORIAL",
            height=24,
            corner_radius=4,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_CYAN,
            font=(FONT_MONO, 9, "bold"),
            command=self._toggle_history,
        )
        self.hist_btn.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.purge_btn = ctk.CTkButton(
            util_row,
            text=f"PURGAR ({self.app.completed_count()})",
            height=24,
            corner_radius=4,
            fg_color=DEL_BG,
            hover_color=DEL_HOVER,
            text_color=TEXT_WARN,
            font=(FONT_MONO, 9, "bold"),
            command=self._purge,
        )
        self.purge_btn.grid(row=0, column=1, sticky="ew", padx=(3, 0))

        ctk.CTkLabel(
            body,
            text=f"HOTKEY GHOST: {self.app.hotkey_label}",
            font=(FONT_MONO, 9),
            text_color=TEXT_DIM,
            height=14,
        ).pack(anchor="w", pady=(2, 0))

        self.bind("<Escape>", lambda _e: self.close_self())

        self.update_idletasks()
        self.position_near_app()
        self.deiconify()
        apply_win32_exstyle(self, False, 0.96)

    def _on_audio_mode(self, val: str) -> None:
        self.app.stop_audio()
        self.app.store.config["sound_mode"] = val
        self.app.store.save()
        self.app.refresh_sound_flags()
        self._refresh_wav_ui()

    def _pick_wav(self) -> None:
        self.app.picking_file = True
        self.attributes("-topmost", False)
        self.app.attributes("-topmost", False)
        self.app.body.attributes("-topmost", False)
        cur = str(self.app.store.config.get("wav_path", "")).strip()
        initial_dir = os.path.dirname(cur) if cur and os.path.isdir(os.path.dirname(cur)) else get_app_dir()
        try:
            chosen = filedialog.askopenfilename(
                parent=self,
                title="SELECCIONAR WAV",
                initialdir=initial_dir,
                filetypes=[("Audio WAV", "*.wav")],
            )
        finally:
            self.app.picking_file = False
            if self.app.winfo_exists():
                self.app.attributes("-topmost", True)
            if self.app.body.winfo_exists():
                self.app.body.attributes("-topmost", True)
            if self.winfo_exists():
                self.attributes("-topmost", True)
                self.lift()
        if not chosen:
            return
        path = os.path.abspath(chosen)
        dur = get_wav_duration(path)
        if dur is None:
            self.wav_lbl.configure(text="ERR: WAV NO PCM", text_color=TEXT_WARN)
            return
        self.app.stop_audio()
        self.app.store.config["wav_path"] = path
        self.app.store.config["sound_mode"] = "WAV"
        self.audio_mode_var.set("WAV")
        self.app.store.save()
        self.app.update_wav_cache()
        self.app.refresh_sound_flags()
        self._refresh_wav_ui()

    def _clear_wav(self) -> None:
        self.app.stop_audio()
        self.app.store.config["wav_path"] = ""
        self.app.store.config["sound_mode"] = "BEEP"
        self.audio_mode_var.set("BEEP")
        self.app.store.save()
        self.app.update_wav_cache()
        self.app.refresh_sound_flags()
        self._refresh_wav_ui()

    def _refresh_wav_ui(self) -> None:
        wav_path = str(self.app.store.config.get("wav_path", "")).strip()
        mode = str(self.app.store.config.get("sound_mode", "BEEP"))
        if IS_WIN:
            self.wav_clear_btn.configure(state="normal" if wav_path else "disabled")
        if not wav_path:
            self.wav_lbl.configure(text="SIN WAV", text_color=TEXT_DIM)
            return
        if not os.path.isfile(wav_path):
            self.wav_lbl.configure(text="WAV NO HALLADO", text_color=TEXT_WARN)
            return
        dur = get_wav_duration(wav_path)
        short = truncate_text(os.path.basename(wav_path), 19)
        if dur is None:
            self.wav_lbl.configure(text=f"{short} (ERR)", text_color=TEXT_WARN)
            return
        col = TEXT_OK if mode == "WAV" else TEXT_CYAN
        self.wav_lbl.configure(text=f"{short} ({dur:.1f}S)", text_color=col)

    def _autostart_color(self, enabled: bool, tag: str, diff: bool) -> str:
        if enabled and not diff:
            return TEXT_OK
        if diff or tag == "BLOQ WIN":
            return TEXT_WARN
        return TEXT_DIM

    def _on_autostart_toggle(self) -> None:
        want = bool(self.auto_var.get())
        ok = self.app.toggle_autostart(want)
        if not ok:
            self.auto_var.set(not want)
            self.auto_state_lbl.configure(text="REG: ERR", text_color=TEXT_WARN)
            return
        self._refresh_autostart_ui()

    def _on_autostart_sync(self) -> None:
        ok = self.app.toggle_autostart(True)
        if not ok:
            self.auto_state_lbl.configure(text="REG: ERR", text_color=TEXT_WARN)
            return
        self._refresh_autostart_ui()

    def _refresh_autostart_ui(self) -> None:
        enabled, tag, diff = self.app.get_autostart_status()
        self.auto_var.set(enabled)
        self.auto_state_lbl.configure(
            text=tag,
            text_color=self._autostart_color(enabled, tag, diff),
        )
        self.auto_sync_btn.pack_forget()
        if diff:
            self.auto_sync_btn.pack(side="right", padx=(4, 4))

    def _on_alpha_active(self, val: float) -> None:
        pct = max(35, min(100, int(round(val))))
        v = round(pct / 100.0, 2)
        self.app.store.config["alpha_active"] = v
        self.act_lbl.configure(text=f"OPACIDAD ACTIVA: {pct}%")
        self.app.apply_lock_and_alpha(save=True)

    def _on_alpha_locked(self, val: float) -> None:
        pct = max(20, min(90, int(round(val))))
        v = round(pct / 100.0, 2)
        self.app.store.config["alpha_locked"] = v
        self.lck_lbl.configure(text=f"OPACIDAD BLOQ: {pct}%")
        self.app.apply_lock_and_alpha(save=True)

    def _on_sound_toggle(self) -> None:
        enabled = bool(self.snd_var.get())
        self.app.store.config["sound_enabled"] = enabled
        self.app.store.save()
        if not enabled:
            self.app.stop_audio()
        self.app.refresh_sound_flags()

    def _on_repeat_sec(self, val: str) -> None:
        secs = int(val.replace("S", ""))
        self.app.store.config["repeat_alert_sec"] = secs
        self.app.repeat_alert_sec = secs
        self.app.store.save()

    def _toggle_history(self) -> None:
        self.app.toggle_history_view()
        self.hist_btn.configure(text="VER ACTIVAS" if self.app.show_history else "HISTORIAL")
        self.purge_btn.configure(text=f"PURGAR ({self.app.completed_count()})")

    def _purge(self) -> None:
        self.app.purge_completed()
        self.purge_btn.configure(text=f"PURGAR ({self.app.completed_count()})")

    def position_near_app(self) -> None:
        self.update_idletasks()
        h = self.winfo_reqheight()
        w = WIDGET_W
        bar_x = self.app.winfo_x()
        bar_y = self.app.winfo_y()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        target_x = max(4, min(bar_x, screen_w - w - 4))
        target_y = bar_y - h - 6
        if target_y < 10:
            target_y = bar_y + self.app.winfo_height() + self.app.body_visible_height() + 8
        if target_y + h > screen_h - 48:
            target_y = max(10, screen_h - h - 54)
        self.geometry(f"{w}x{h}+{target_x}+{target_y}")

    def close_self(self) -> None:
        self.app.cfg_win = None
        if self.winfo_exists():
            self.destroy()


class ReminderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.store = DataStore(DATA_PATH)
        self.full_ghost = False
        self.show_history = False
        self.pulse_state = False
        self.picking_file = False
        self.tray_icon: Optional[Any] = None
        self.last_topmost_raise = 0.0
        self.hotkey_label = "NO DISPONIBLE"

        self.cmd_queue: queue.Queue[str] = queue.Queue()
        self.once_audio_queue: queue.Queue[bool] = queue.Queue()
        self.stop_event = threading.Event()
        self.audio_lock = threading.Lock()
        self.insist_ringing = False
        self.sound_enabled_flag = bool(self.store.config["sound_enabled"])
        self.sound_mode_flag = "WAV" if self.store.config.get("sound_mode") == "WAV" else "BEEP"
        self.wav_path_flag = str(self.store.config.get("wav_path", "")).strip()
        self.wav_duration_flag = 0.0
        self.repeat_alert_sec = int(self.store.config["repeat_alert_sec"])
        self.update_wav_cache()
        self.refresh_sound_flags()

        self.drag_off_x = 0
        self.drag_off_y = 0
        self.dragging = False

        self.add_win: Optional[AlarmDialog] = None
        self.cfg_win: Optional[ConfigDialog] = None
        self.row_signature: tuple[Any, ...] = ()
        self.countdown_labels: dict[str, ctk.CTkLabel] = {}

        self.title("ALARMAS")
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color=BG_BAR)

        self._build_bar()
        self._build_body()

        self.geometry(f"{WIDGET_W}x{BAR_H}")
        self._render_body(force=True)
        self.deiconify()
        if not bool(self.store.config["collapsed"]):
            self.body.deiconify()
        else:
            self.body.withdraw()
        self.update()
        self._init_position()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._post_init_styles()

        if IS_WIN:
            threading.Thread(target=self._hotkey_worker, daemon=True).start()
            threading.Thread(target=self._sound_worker, daemon=True).start()
            self._start_tray_icon()

        self._tick()

    def update_wav_cache(self) -> None:
        path = str(self.store.config.get("wav_path", "")).strip()
        self.wav_path_flag = path
        dur = get_wav_duration(path)
        self.wav_duration_flag = dur if dur is not None else 0.0

    def get_autostart_status(self) -> tuple[bool, str, bool]:
        if not IS_WIN:
            return (False, "SOLO WIN", False)
        reg_val = read_autostart_value()
        if not reg_val:
            return (False, "REG: OFF", False)
        current_cmd = build_autostart_command()
        is_diff = os.path.normcase(reg_val.strip()) != os.path.normcase(current_cmd.strip())
        if is_startup_approved_disabled():
            return (False, "BLOQ WIN", is_diff)
        if is_diff:
            return (True, "RUTA DIFF", True)
        mode_tag = "REG: EXE" if getattr(sys, "frozen", False) else "REG: PY"
        return (True, mode_tag, False)

    def toggle_autostart(self, enabled: bool) -> bool:
        ok = set_autostart(enabled)
        if ok:
            self.store.config["autostart"] = enabled
            self.store.save()
        return ok

    def _build_bar(self) -> None:
        self.bar_frame = ctk.CTkFrame(
            self,
            fg_color=BG_BAR,
            border_width=1,
            border_color=BORDER_IDLE,
            corner_radius=5,
            width=WIDGET_W,
            height=BAR_H,
        )
        self.bar_frame.pack(fill="both", expand=True)
        self.bar_frame.pack_propagate(False)

        self.dot = ctk.CTkFrame(
            self.bar_frame,
            width=8,
            height=8,
            corner_radius=4,
            fg_color=BORDER_ACTIVE,
        )
        self.dot.pack(side="left", padx=(8, 5))

        self.title_lbl = ctk.CTkLabel(
            self.bar_frame,
            text="ALARMAS [0]",
            font=(FONT_MONO, 10, "bold"),
            text_color=TEXT_MAIN,
            height=20,
        )
        self.title_lbl.pack(side="left", padx=(0, 6))

        for w in (self.bar_frame, self.dot, self.title_lbl):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._end_drag)

        self.close_btn = ctk.CTkButton(
            self.bar_frame,
            text="×",
            width=22,
            height=22,
            corner_radius=3,
            fg_color="transparent",
            hover_color=DEL_BG,
            text_color=TEXT_DIM,
            font=(FONT_UI, 12, "bold"),
            command=self.on_close,
        )
        self.close_btn.pack(side="right", padx=(1, 4))

        self.cfg_btn = ctk.CTkButton(
            self.bar_frame,
            text="≡",
            width=22,
            height=22,
            corner_radius=3,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=TEXT_DIM,
            font=(FONT_MONO, 12, "bold"),
            command=self.toggle_config_dialog,
        )
        self.cfg_btn.pack(side="right", padx=1)

        self.collapse_btn = ctk.CTkButton(
            self.bar_frame,
            text="▼" if bool(self.store.config["collapsed"]) else "−",
            width=22,
            height=22,
            corner_radius=3,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=TEXT_DIM,
            font=(FONT_MONO, 11, "bold"),
            command=self.toggle_collapse,
        )
        self.collapse_btn.pack(side="right", padx=1)

        self.add_btn = ctk.CTkButton(
            self.bar_frame,
            text="+",
            width=22,
            height=22,
            corner_radius=3,
            fg_color=BTN_BG,
            hover_color=ACCENT,
            text_color=TEXT_CYAN,
            font=(FONT_MONO, 12, "bold"),
            command=self.toggle_add_dialog,
        )
        self.add_btn.pack(side="right", padx=(2, 2))

        initial_switch = "OFF" if bool(self.store.config["body_locked"]) else "ON"
        self.click_var = ctk.StringVar(value=initial_switch)
        self.click_switch = ctk.CTkSwitch(
            self.bar_frame,
            text="CLIC",
            variable=self.click_var,
            onvalue="ON",
            offvalue="OFF",
            state="disabled",
            width=66,
            height=18,
            switch_width=30,
            switch_height=14,
            fg_color="#1E293B",
            progress_color=ACCENT,
            button_color=TEXT_MAIN,
            button_hover_color=TEXT_CYAN,
            text_color=TEXT_DIM,
            font=(FONT_MONO, 9, "bold"),
        )
        self.click_switch.pack(side="right", padx=(2, 6))

    def _build_body(self) -> None:
        self.body = ctk.CTkToplevel(self)
        self.body.withdraw()
        self.body.overrideredirect(True)
        self.body.attributes("-topmost", True)
        self.body.configure(fg_color=BG_BODY)

        self.body_frame = ctk.CTkFrame(
            self.body,
            fg_color=BG_BODY,
            border_width=1,
            border_color=BORDER_IDLE,
            corner_radius=5,
        )
        self.body_frame.pack(fill="both", expand=True)

        self.alert_holder = ctk.CTkFrame(self.body_frame, fg_color="transparent", height=0)

        self.list_holder = ctk.CTkFrame(self.body_frame, fg_color="transparent", height=0)
        self.list_holder.pack(fill="both", expand=True, padx=4, pady=(4, 2))

        self.status_bar = ctk.CTkFrame(
            self.body_frame,
            fg_color=BG_BAR,
            height=20,
            corner_radius=3,
        )
        self.status_bar.pack(fill="x", padx=2, pady=(0, 2))
        self.status_bar.pack_propagate(False)

        self.status_lbl = ctk.CTkLabel(
            self.status_bar,
            text="JSON: OK | OPAC: 84%",
            font=(FONT_MONO, 8),
            text_color=TEXT_DIM,
            height=14,
        )
        self.status_lbl.pack(side="left", padx=6)

        self.mode_lbl = ctk.CTkLabel(
            self.status_bar,
            text="CLIC ACTIVO",
            font=(FONT_MONO, 8, "bold"),
            text_color=TEXT_CYAN,
            height=14,
        )
        self.mode_lbl.pack(side="right", padx=6)

    def _post_init_styles(self) -> None:
        self.apply_lock_and_alpha(save=False)
        self._reposition_children()
        self.update_idletasks()
        self.lift()
        if not bool(self.store.config["collapsed"]):
            self.body.lift()

    def _init_position(self) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        bw = max(int(self.winfo_width()), WIDGET_W)
        bh = max(int(self.winfo_height()), BAR_H)
        body_h = 0 if bool(self.store.config["collapsed"]) else max(int(self.body.winfo_height()), 80)
        cfg_x = self.store.config.get("x")
        cfg_y = self.store.config.get("y")
        if isinstance(cfg_x, int) and isinstance(cfg_y, int):
            x = max(4, min(cfg_x, sw - bw - 4))
            y = max(4, min(cfg_y, sh - bh - body_h - 4))
            self.geometry(f"+{x}+{y}")
            self.store.config["x"] = x
            self.store.config["y"] = y
            self.store.save()
            self._reposition_children()
        else:
            preset = str(self.store.config.get("position_preset", "INF-DER"))
            self.apply_position_preset(preset)

    def body_visible_height(self) -> int:
        if bool(self.store.config["collapsed"]):
            return 0
        self.body.update_idletasks()
        return int(self.body.winfo_height())

    def apply_position_preset(self, preset: str) -> None:
        self.store.config["position_preset"] = preset
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        bw = max(int(self.winfo_width()), WIDGET_W)
        bh = max(int(self.winfo_height()), BAR_H)
        body_h = 0 if bool(self.store.config["collapsed"]) else max(int(self.body.winfo_height()), 80)
        margin_x = 18
        margin_top = 18
        margin_bot = 56
        if preset == "SUP-IZQ":
            x, y = margin_x, margin_top
        elif preset == "SUP-DER":
            x, y = sw - bw - margin_x, margin_top
        elif preset == "INF-IZQ":
            x, y = margin_x, sh - bh - body_h - margin_bot
        else:
            x, y = sw - bw - margin_x, sh - bh - body_h - margin_bot
        x = max(4, min(x, sw - bw - 4))
        y = max(4, min(y, sh - bh - body_h - 4))
        self.geometry(f"+{x}+{y}")
        self.store.config["x"] = x
        self.store.config["y"] = y
        self.store.save()
        self._reposition_children()

    def _start_drag(self, event: tk.Event[Any]) -> None:
        if self.full_ghost:
            return
        self.dragging = True
        self.drag_off_x = int(event.x_root - self.winfo_x())
        self.drag_off_y = int(event.y_root - self.winfo_y())

    def _on_drag(self, event: tk.Event[Any]) -> None:
        if not self.dragging or self.full_ghost:
            return
        new_x = int(event.x_root - self.drag_off_x)
        new_y = int(event.y_root - self.drag_off_y)
        self.geometry(f"+{new_x}+{new_y}")
        self._reposition_children()

    def _end_drag(self, _event: tk.Event[Any]) -> None:
        if not self.dragging:
            return
        self.dragging = False
        self.store.config["x"] = int(self.winfo_x())
        self.store.config["y"] = int(self.winfo_y())
        self.store.save()

    def _reposition_children(self) -> None:
        self.update_idletasks()
        x = int(self.winfo_x())
        y = int(self.winfo_y())
        h = max(int(self.winfo_height()), BAR_H)
        self.body.geometry(f"+{x}+{y + h + 2}")
        if self.add_win is not None and self.add_win.winfo_exists():
            self.add_win.position_near_app()
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.position_near_app()

    def toggle_full_ghost(self) -> None:
        if self.full_ghost:
            self.full_ghost = False
            self.store.config["body_locked"] = False
            self.click_var.set("ON")
        else:
            self.full_ghost = True
            self.store.config["body_locked"] = True
            self.click_var.set("OFF")
        self.apply_lock_and_alpha(save=True)

    def apply_lock_and_alpha(self, save: bool = False) -> None:
        if save:
            self.store.save()
        ringing = any(a.get("estado") == "SONANDO" for a in self.store.alarms)
        body_locked = bool(self.store.config["body_locked"])
        alpha_act = float(self.store.config["alpha_active"])
        alpha_lck = float(self.store.config["alpha_locked"])

        if ringing:
            bar_alpha = 0.96
            body_alpha = 0.96
            bar_ct = False
            body_ct = False
            border = BORDER_ALERT if self.pulse_state else BORDER_ACTIVE
            dot_col = BORDER_ALERT if self.pulse_state else TEXT_MAIN
            mode_txt = "ALERTA"
            mode_col = TEXT_WARN
        elif self.full_ghost:
            bar_alpha = alpha_lck
            body_alpha = alpha_lck
            bar_ct = True
            body_ct = True
            border = BORDER_LOCK
            dot_col = TEXT_LOCK
            mode_txt = "GHOST TOTAL"
            mode_col = TEXT_LOCK
        elif body_locked:
            bar_alpha = min(0.88, alpha_act)
            body_alpha = alpha_lck
            bar_ct = False
            body_ct = True
            border = BORDER_LOCK
            dot_col = TEXT_LOCK
            mode_txt = "BLOQ CLIC"
            mode_col = TEXT_LOCK
        else:
            bar_alpha = alpha_act
            body_alpha = alpha_act
            bar_ct = False
            body_ct = False
            border = BORDER_IDLE
            dot_col = BORDER_ACTIVE
            mode_txt = "CLIC ACTIVO"
            mode_col = TEXT_CYAN

        self.bar_frame.configure(border_color=border)
        self.body_frame.configure(border_color=border)
        self.dot.configure(fg_color=dot_col)
        self.click_switch.configure(text_color=TEXT_MAIN if not body_locked else TEXT_LOCK)
        self.mode_lbl.configure(text=mode_txt, text_color=mode_col)
        j_txt = "OK" if self.store.last_ok else "ERR"
        pct = int(round(body_alpha * 100))
        a_tag = "WAV" if self.sound_mode_flag == "WAV" else "BEEP"
        self.status_lbl.configure(text=f"JSON:{j_txt} | {pct}% | {a_tag} | {self.hotkey_label}")

        apply_win32_exstyle(self, bar_ct, bar_alpha)
        apply_win32_exstyle(self.body, body_ct, body_alpha)

    def toggle_collapse(self) -> None:
        collapsed = not bool(self.store.config["collapsed"])
        self.store.config["collapsed"] = collapsed
        self.store.save()
        if collapsed:
            self.body.withdraw()
            self.collapse_btn.configure(text="▼")
        else:
            self._render_body(force=True)
            self._reposition_children()
            self.body.deiconify()
            self.apply_lock_and_alpha(save=False)
            self.collapse_btn.configure(text="−")

    def toggle_add_dialog(self) -> None:
        if self.add_win is not None and self.add_win.winfo_exists():
            was_editing = self.add_win.editing_id is not None
            self.add_win.close_self()
            if not was_editing:
                return
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.close_self()
        self.add_win = AlarmDialog(self)

    def toggle_edit_dialog(self, alarm_id: str) -> None:
        target = next((a for a in self.store.alarms if a.get("id") == alarm_id), None)
        if target is None:
            return
        if self.add_win is not None and self.add_win.winfo_exists():
            same = self.add_win.editing_id == alarm_id
            self.add_win.close_self()
            if same:
                return
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.close_self()
        self.add_win = AlarmDialog(self, alarm=target)

    def toggle_config_dialog(self) -> None:
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.close_self()
            return
        if self.add_win is not None and self.add_win.winfo_exists():
            self.add_win.close_self()
        self.cfg_win = ConfigDialog(self)

    def toggle_history_view(self) -> None:
        self.show_history = not self.show_history
        if bool(self.store.config["collapsed"]):
            self.toggle_collapse()
        self._render_body(force=True)

    def completed_count(self) -> int:
        return sum(1 for a in self.store.alarms if a.get("estado") == "COMPLETADA")

    def purge_completed(self) -> None:
        self.store.alarms = [a for a in self.store.alarms if a.get("estado") != "COMPLETADA"]
        self.store.save()
        self._render_body(force=True)

    def add_alarm(self, alarm: dict[str, Any]) -> None:
        self.store.alarms.append(alarm)
        self.store.save()
        if bool(self.store.config["collapsed"]):
            self.toggle_collapse()
        if self.show_history:
            self.show_history = False
        self._render_body(force=True)

    def update_alarm(self, alarm_id: str, fields: dict[str, Any]) -> None:
        for a in self.store.alarms:
            if a.get("id") == alarm_id:
                a.update(fields)
                a["estado"] = "ACTIVA"
                break
        self.store.save()
        self.refresh_sound_flags()
        if bool(self.store.config["collapsed"]):
            self.toggle_collapse()
        if self.show_history:
            self.show_history = False
        self._render_body(force=True)
        self.apply_lock_and_alpha(save=False)

    def delete_alarm(self, alarm_id: str) -> None:
        if self.add_win is not None and self.add_win.winfo_exists():
            if self.add_win.editing_id == alarm_id:
                self.add_win.close_self()
        self.store.alarms = [a for a in self.store.alarms if a.get("id") != alarm_id]
        self.store.save()
        self.refresh_sound_flags()
        self._render_body(force=True)
        self.apply_lock_and_alpha(save=False)

    def complete_alarm(self, alarm_id: str) -> None:
        now = datetime.now().replace(microsecond=0)
        for a in self.store.alarms:
            if a.get("id") == alarm_id:
                rep = str(a.get("repetir", "UNICA"))
                if rep == "UNICA":
                    a["estado"] = "COMPLETADA"
                else:
                    nxt = compute_next_target(a, now)
                    a["target_iso"] = nxt.isoformat(timespec="seconds")
                    a["estado"] = "ACTIVA"
                break
        self.store.save()
        self.refresh_sound_flags()
        if not self.insist_ringing:
            self.stop_audio()
        self._render_body(force=True)
        self.apply_lock_and_alpha(save=False)

    def snooze_alarm(self, alarm_id: str, minutes: int) -> None:
        now = datetime.now().replace(microsecond=0)
        nxt = (now + timedelta(minutes=minutes)).replace(microsecond=0)
        for a in self.store.alarms:
            if a.get("id") == alarm_id:
                a["target_iso"] = nxt.isoformat(timespec="seconds")
                a["estado"] = "ACTIVA"
                break
        self.store.save()
        self.refresh_sound_flags()
        if not self.insist_ringing:
            self.stop_audio()
        self._render_body(force=True)
        self.apply_lock_and_alpha(save=False)

    def reactivate_alarm(self, alarm_id: str) -> None:
        now = datetime.now().replace(microsecond=0)
        for a in self.store.alarms:
            if a.get("id") == alarm_id:
                rep = str(a.get("repetir", "UNICA"))
                if rep == "INTERVALO":
                    nxt = compute_next_target(a, now)
                else:
                    hhmm = str(a.get("base_hhmm", ""))
                    if len(hhmm) == 5 and ":" in hhmm:
                        nxt = compute_next_target(
                            {"repetir": "DIARIA", "base_hhmm": hhmm}, now
                        )
                    else:
                        nxt = (now + timedelta(minutes=10)).replace(microsecond=0)
                a["target_iso"] = nxt.isoformat(timespec="seconds")
                a["estado"] = "ACTIVA"
                break
        self.store.save()
        self._render_body(force=True)

    def refresh_sound_flags(self) -> None:
        self.sound_enabled_flag = bool(self.store.config["sound_enabled"])
        self.sound_mode_flag = "WAV" if self.store.config.get("sound_mode") == "WAV" else "BEEP"
        self.repeat_alert_sec = int(self.store.config["repeat_alert_sec"])
        self.insist_ringing = any(
            a.get("estado") == "SONANDO" and bool(a.get("insistente", True))
            for a in self.store.alarms
        )

    def test_audio(self) -> None:
        if IS_WIN:
            self.stop_audio()
            self.once_audio_queue.put(True)

    def stop_audio(self) -> None:
        if not IS_WIN or winsound is None:
            return
        with self.audio_lock:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

    def _sorted_active(self) -> list[dict[str, Any]]:
        items = [a for a in self.store.alarms if a.get("estado") in ("ACTIVA", "SONANDO")]

        def sort_key(x: dict[str, Any]) -> tuple[int, str]:
            prio = 0 if x.get("estado") == "SONANDO" else 1
            return (prio, str(x.get("target_iso", "")))

        items.sort(key=sort_key)
        return items

    def _sorted_completed(self) -> list[dict[str, Any]]:
        items = [a for a in self.store.alarms if a.get("estado") == "COMPLETADA"]
        items.sort(key=lambda x: str(x.get("target_iso", "")), reverse=True)
        return items

    def _build_signature(self) -> tuple[Any, ...]:
        items = self._sorted_completed() if self.show_history else self._sorted_active()
        rows = tuple(
            (
                a.get("id"),
                a.get("estado"),
                a.get("titulo"),
                a.get("target_iso"),
                a.get("repetir"),
                a.get("intervalo_min"),
                a.get("insistente"),
            )
            for a in items
        )
        return (self.show_history, rows)

    def _render_body(self, force: bool = False) -> None:
        sig = self._build_signature()
        active_all = self._sorted_active()
        self.title_lbl.configure(text=f"ALARMAS [{len(active_all)}]")

        if not force and sig == self.row_signature:
            return
        self.row_signature = sig
        self.countdown_labels.clear()

        for child in self.alert_holder.winfo_children():
            child.destroy()
        for child in self.list_holder.winfo_children():
            child.destroy()

        ringing = [a for a in active_all if a.get("estado") == "SONANDO"]
        alert_h = 0
        if ringing and not self.show_history:
            if not self.alert_holder.winfo_manager():
                self.alert_holder.pack(fill="x", padx=5, pady=(5, 0), before=self.list_holder)
            lead = ringing[0]
            extra = len(ringing) - 1
            extra_txt = f" (+{extra})" if extra > 0 else ""
            t_dt = parse_iso(str(lead.get("target_iso", "")))
            t_str = t_dt.strftime("%H:%M") if t_dt else "--:--"

            card = ctk.CTkFrame(
                self.alert_holder,
                fg_color=BG_ALERT,
                border_width=1,
                border_color=BORDER_ALERT,
                corner_radius=4,
            )
            card.pack(fill="x", pady=(0, 3))

            ctk.CTkLabel(
                card,
                text=f"ALERTA // {t_str}{extra_txt}",
                font=(FONT_MONO, 9, "bold"),
                text_color=TEXT_WARN,
                height=14,
            ).pack(anchor="w", padx=8, pady=(5, 0))

            ctk.CTkLabel(
                card,
                text=truncate_text(str(lead.get("titulo", "")), 36).upper(),
                font=(FONT_UI, 11, "bold"),
                text_color=TEXT_MAIN,
                height=16,
            ).pack(anchor="w", padx=8, pady=(1, 5))

            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.pack(fill="x", padx=6, pady=(0, 6))
            btns.grid_columnconfigure((0, 1, 2), weight=1)

            aid = str(lead["id"])
            ctk.CTkButton(
                btns,
                text="OK",
                height=24,
                corner_radius=3,
                fg_color=OK_BG,
                hover_color=OK_HOVER,
                text_color=TEXT_OK,
                font=(FONT_MONO, 10, "bold"),
                command=lambda i=aid: self.complete_alarm(i),
            ).grid(row=0, column=0, sticky="ew", padx=2)

            ctk.CTkButton(
                btns,
                text="+5M",
                height=24,
                corner_radius=3,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=TEXT_CYAN,
                font=(FONT_MONO, 10, "bold"),
                command=lambda i=aid: self.snooze_alarm(i, 5),
            ).grid(row=0, column=1, sticky="ew", padx=2)

            ctk.CTkButton(
                btns,
                text="+15M",
                height=24,
                corner_radius=3,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=TEXT_CYAN,
                font=(FONT_MONO, 10, "bold"),
                command=lambda i=aid: self.snooze_alarm(i, 15),
            ).grid(row=0, column=2, sticky="ew", padx=2)
            alert_h = 82
        else:
            self.alert_holder.pack_forget()

        if self.show_history:
            items = self._sorted_completed()
            hdr = ctk.CTkLabel(
                self.list_holder,
                text=f"HISTORIAL COMPLETADAS [{len(items)}]",
                font=(FONT_MONO, 8, "bold"),
                text_color=TEXT_DIM,
                height=14,
            )
            hdr.pack(anchor="w", padx=4, pady=(0, 2))
            hdr_h = 18
        else:
            items = [a for a in active_all if a.get("estado") == "ACTIVA"]
            hdr_h = 0

        if not items:
            empty_txt = "SIN COMPLETADAS" if self.show_history else (
                "SIN PENDIENTES" if not ringing else "SIN OTRAS ALARMAS"
            )
            ctk.CTkLabel(
                self.list_holder,
                text=empty_txt,
                font=(FONT_MONO, 9),
                text_color=TEXT_DIM,
                height=32,
            ).pack(fill="x", pady=4)
            list_h = 40
        else:
            row_h = 42
            visible_rows = min(len(items), 5)
            scroll_h = max(row_h + 4, visible_rows * row_h + 4)

            if len(items) > 5:
                container: tk.Misc = ctk.CTkScrollableFrame(
                    self.list_holder,
                    fg_color=BG_BODY,
                    height=scroll_h,
                    corner_radius=0,
                    scrollbar_button_color=BORDER_IDLE,
                    scrollbar_button_hover_color=ACCENT,
                )
                container.pack(fill="both", expand=True)
            else:
                container = ctk.CTkFrame(self.list_holder, fg_color="transparent")
                container.pack(fill="both", expand=True)

            now = datetime.now()
            for alarm in items:
                self._render_row(container, alarm, now)
            list_h = scroll_h

        total_body_h = alert_h + hdr_h + list_h + 34
        self.body.geometry(f"{WIDGET_W}x{total_body_h}")
        self._reposition_children()

    def _render_row(self, parent: tk.Misc, alarm: dict[str, Any], now: datetime) -> None:
        aid = str(alarm["id"])
        t_dt = parse_iso(str(alarm.get("target_iso", "")))
        t_str = t_dt.strftime("%H:%M") if t_dt else "--:--"
        d_str = t_dt.strftime("%d/%m") if t_dt and t_dt.date() != now.date() else ""
        clock_txt = f"{t_str} {d_str}".strip()

        row = ctk.CTkFrame(
            parent,
            fg_color=BG_CARD,
            border_width=1,
            border_color=BORDER_IDLE,
            corner_radius=4,
            height=38,
        )
        row.pack(fill="x", pady=2, padx=1)
        row.pack_propagate(False)

        left = ctk.CTkFrame(row, fg_color="transparent", width=68)
        left.pack(side="left", padx=(6, 4), pady=2)
        left.pack_propagate(False)

        ctk.CTkLabel(
            left,
            text=clock_txt,
            font=(FONT_MONO, 8),
            text_color=TEXT_DIM,
            height=12,
        ).pack(anchor="w")

        if self.show_history:
            cd_txt = "LISTA"
            cd_col = TEXT_OK
        else:
            secs = (t_dt - now).total_seconds() if t_dt else 0.0
            cd_txt = format_countdown(secs)
            cd_col = TEXT_WARN if secs <= 60 else TEXT_CYAN

        cd_lbl = ctk.CTkLabel(
            left,
            text=cd_txt,
            font=(FONT_MONO, 10, "bold"),
            text_color=cd_col,
            height=16,
        )
        cd_lbl.pack(anchor="w")
        if not self.show_history:
            self.countdown_labels[aid] = cd_lbl

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", padx=(2, 4))

        ctk.CTkButton(
            right,
            text="✎",
            width=22,
            height=22,
            corner_radius=3,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_MAIN,
            font=(FONT_UI, 11),
            command=lambda i=aid: self.toggle_edit_dialog(i),
        ).pack(side="left", padx=1)

        if self.show_history:
            ctk.CTkButton(
                right,
                text="↺",
                width=22,
                height=22,
                corner_radius=3,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=TEXT_CYAN,
                font=(FONT_MONO, 11, "bold"),
                command=lambda i=aid: self.reactivate_alarm(i),
            ).pack(side="left", padx=1)
        else:
            ctk.CTkButton(
                right,
                text="✓",
                width=22,
                height=22,
                corner_radius=3,
                fg_color=OK_BG,
                hover_color=OK_HOVER,
                text_color=TEXT_OK,
                font=(FONT_MONO, 10, "bold"),
                command=lambda i=aid: self.complete_alarm(i),
            ).pack(side="left", padx=1)

        ctk.CTkButton(
            right,
            text="×",
            width=22,
            height=22,
            corner_radius=3,
            fg_color=DEL_BG,
            hover_color=DEL_HOVER,
            text_color=TEXT_WARN,
            font=(FONT_MONO, 11, "bold"),
            command=lambda i=aid: self.delete_alarm(i),
        ).pack(side="left", padx=1)

        mid = ctk.CTkFrame(row, fg_color="transparent")
        mid.pack(side="left", fill="both", expand=True, pady=2)

        t_lbl = ctk.CTkLabel(
            mid,
            text=truncate_text(str(alarm.get("titulo", "")), 22),
            font=(FONT_UI, 10, "bold"),
            text_color=TEXT_MAIN,
            height=15,
            anchor="w",
        )
        t_lbl.pack(fill="x")

        meta_tag = repeat_tag(alarm)
        if bool(alarm.get("insistente", True)):
            meta_tag += " | INS"
        m_lbl = ctk.CTkLabel(
            mid,
            text=meta_tag,
            font=(FONT_MONO, 8),
            text_color=TEXT_DIM,
            height=12,
            anchor="w",
        )
        m_lbl.pack(fill="x")

        for w in (row, mid, t_lbl, m_lbl):
            w.bind("<Double-Button-1>", lambda _e, i=aid: self.toggle_edit_dialog(i))

    def _tick(self) -> None:
        if self.stop_event.is_set():
            return

        while not self.cmd_queue.empty():
            try:
                cmd = self.cmd_queue.get_nowait()
                if cmd == "toggle_ghost":
                    self.toggle_full_ghost()
                elif cmd == "toggle_collapse":
                    self.toggle_collapse()
                elif cmd == "quit_app":
                    self.on_close()
                    return
                elif cmd.startswith("hotkey:"):
                    self.hotkey_label = cmd.split(":", 1)[1]
                    self.apply_lock_and_alpha(save=False)
            except queue.Empty:
                break

        now = datetime.now()
        changed = False
        new_ring_ids: list[str] = []

        for a in self.store.alarms:
            if a.get("estado") == "ACTIVA":
                t_dt = parse_iso(str(a.get("target_iso", "")))
                if t_dt is not None and now >= t_dt:
                    a["estado"] = "SONANDO"
                    changed = True
                    new_ring_ids.append(str(a["id"]))

        if changed:
            self.store.save()
            self.full_ghost = False
            self.store.config["body_locked"] = False
            self.click_var.set("ON")
            if bool(self.store.config["collapsed"]):
                self.toggle_collapse()
            if self.show_history:
                self.show_history = False
            self.refresh_sound_flags()
            for aid in new_ring_ids:
                for a in self.store.alarms:
                    if a.get("id") == aid and not bool(a.get("insistente", True)):
                        if self.sound_enabled_flag and IS_WIN:
                            self.once_audio_queue.put(True)
            self._render_body(force=True)
            self.apply_lock_and_alpha(save=False)
            if not self.picking_file:
                self.lift()
                self.body.lift()

        ringing_now = [a for a in self.store.alarms if a.get("estado") == "SONANDO"]
        if ringing_now:
            self.pulse_state = not self.pulse_state
            b_col = BORDER_ALERT if self.pulse_state else BORDER_ACTIVE
            d_col = BORDER_ALERT if self.pulse_state else TEXT_MAIN
            self.bar_frame.configure(border_color=b_col)
            self.body_frame.configure(border_color=b_col)
            self.dot.configure(fg_color=d_col)
            now_mono = time.monotonic()
            if not self.picking_file and now_mono - self.last_topmost_raise >= 3.0:
                self.last_topmost_raise = now_mono
                self.attributes("-topmost", True)
                self.body.attributes("-topmost", True)
                self.lift()
                self.body.lift()

        if not self.show_history:
            for a in self.store.alarms:
                if a.get("estado") == "ACTIVA":
                    aid = str(a["id"])
                    lbl = self.countdown_labels.get(aid)
                    if lbl is not None and lbl.winfo_exists():
                        t_dt = parse_iso(str(a.get("target_iso", "")))
                        secs = (t_dt - now).total_seconds() if t_dt else 0.0
                        lbl.configure(
                            text=format_countdown(secs),
                            text_color=TEXT_WARN if secs <= 60 else TEXT_CYAN,
                        )

        self.refresh_sound_flags()
        self.after(500, self._tick)

    def _hotkey_worker(self) -> None:
        if USER32 is None:
            return
        hk_id = 0
        if USER32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_L):
            hk_id = 1
            self.cmd_queue.put("hotkey:CTRL+ALT+L")
        elif USER32.RegisterHotKey(None, 2, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_F8):
            hk_id = 2
            self.cmd_queue.put("hotkey:CTRL+ALT+F8")
        else:
            self.cmd_queue.put("hotkey:SIN HOTKEY")

        msg = wintypes.MSG()
        while not self.stop_event.is_set():
            while USER32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_HOTKEY and msg.wParam in (1, 2):
                    self.cmd_queue.put("toggle_ghost")
            self.stop_event.wait(0.05)

        if hk_id:
            USER32.UnregisterHotKey(None, hk_id)

    def _play_beep_pattern(self) -> float:
        if winsound is None:
            return 0.35
        try:
            winsound.Beep(1280, 110)
            time.sleep(0.06)
            winsound.Beep(1640, 150)
        except Exception:
            try:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass
        return 0.35

    def _play_audio_once(self) -> float:
        if winsound is None:
            return 0.35
        if self.sound_mode_flag == "WAV" and self.wav_path_flag and os.path.isfile(self.wav_path_flag):
            dur = self.wav_duration_flag
            if dur <= 0.0:
                checked = get_wav_duration(self.wav_path_flag)
                dur = checked if checked is not None else 0.0
                self.wav_duration_flag = dur
            if dur > 0.0:
                with self.audio_lock:
                    try:
                        winsound.PlaySound(
                            self.wav_path_flag,
                            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                        )
                        return dur
                    except Exception:
                        pass
        return self._play_beep_pattern()

    def _sound_worker(self) -> None:
        was_insist = False
        while not self.stop_event.is_set():
            try:
                _ = self.once_audio_queue.get_nowait()
                self._play_audio_once()
            except queue.Empty:
                pass

            if self.insist_ringing and self.sound_enabled_flag:
                was_insist = True
                dur = self._play_audio_once()
                wait_s = max(float(max(2, self.repeat_alert_sec)), dur + 0.15)
                elapsed = 0.0
                while elapsed < wait_s and not self.stop_event.is_set():
                    if not self.insist_ringing or not self.sound_enabled_flag:
                        self.stop_audio()
                        was_insist = False
                        break
                    if not self.once_audio_queue.empty():
                        break
                    self.stop_event.wait(0.15)
                    elapsed += 0.15
            else:
                if was_insist:
                    self.stop_audio()
                    was_insist = False
                self.stop_event.wait(0.2)

    def _start_tray_icon(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem(
                "Bloq/Desbloq clic (Ctrl+Alt+L)",
                lambda _icon, _item: self.cmd_queue.put("toggle_ghost"),
                default=True,
            ),
            pystray.MenuItem(
                "Mostrar / Colapsar",
                lambda _icon, _item: self.cmd_queue.put("toggle_collapse"),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Salir",
                lambda _icon, _item: self.cmd_queue.put("quit_app"),
            ),
        )
        icon = pystray.Icon(
            "AlarmaRecordatorios",
            build_tray_icon(),
            "Alarma de Recordatorios",
            menu,
        )
        self.tray_icon = icon
        threading.Thread(target=icon.run, daemon=True).start()

    def on_close(self) -> None:
        self.stop_event.set()
        self.stop_audio()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.store.config["x"] = int(self.winfo_x())
        self.store.config["y"] = int(self.winfo_y())
        self.store.save()
        if self.add_win is not None and self.add_win.winfo_exists():
            self.add_win.destroy()
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.destroy()
        if self.body.winfo_exists():
            self.body.destroy()
        self.destroy()


if __name__ == "__main__":
    acquired, mutex_handle = acquire_single_instance()
    if not acquired:
        sys.exit(0)
    try:
        app = ReminderApp()
        app.mainloop()
    finally:
        release_single_instance(mutex_handle)
