"""The icon near the Windows clock. Tsumugi.exe has no window, so this is where it is opened, linked and stopped.

Only `main.py --tray` uses it, on Windows, but for `hold_lock`, which every start uses. The Windows libraries load inside the calls, so the module imports anywhere.
`tray.ico` is frontend/public/favicon.svg on a white plate, which shows on a dark taskbar too.
"""
import ctypes
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path
from typing import IO

logger = logging.getLogger(__name__)

# The label and what a click does; None greys the entry out. None in place of a pair is a line between entries.
Entry = tuple[str, Callable[[], object] | None] | None

_ICON = Path(__file__).with_name("tray.ico")
_WM_QUERYENDSESSION, _WM_ENDSESSION, _WM_LBUTTONUP, _WM_RBUTTONUP = 0x11, 0x16, 0x202, 0x205
_WM_ICON = 0x8001  # WM_APP + 1: what the icon sends its window


class _WindowClass(ctypes.Structure):  # WNDCLASSW
    _fields_ = [("style", wintypes.UINT), ("proc", ctypes.c_void_p), ("class_extra", ctypes.c_int),
                ("window_extra", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON),
                ("cursor", wintypes.HANDLE), ("background", wintypes.HBRUSH), ("menu_name", wintypes.LPCWSTR),
                ("name", wintypes.LPCWSTR)]


class _NotifyIcon(ctypes.Structure):  # NOTIFYICONDATAW
    _fields_ = [("size", wintypes.DWORD), ("window", wintypes.HWND), ("id", wintypes.UINT), ("flags", wintypes.UINT),
                ("message", wintypes.UINT), ("icon", wintypes.HICON), ("tip", wintypes.WCHAR * 128),
                ("state", wintypes.DWORD), ("state_mask", wintypes.DWORD), ("info", wintypes.WCHAR * 256),
                ("version", wintypes.UINT), ("info_title", wintypes.WCHAR * 64), ("info_flags", wintypes.DWORD),
                ("guid", wintypes.DWORD * 4), ("balloon_icon", wintypes.HICON)]


_USER32 = (
    ("RegisterClassW", [ctypes.POINTER(_WindowClass)], wintypes.ATOM),
    ("CreateWindowExW", [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                         wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p], wintypes.HWND),
    ("DefWindowProcW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t),
    ("GetMessageW", [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT], ctypes.c_int),
    ("DispatchMessageW", [ctypes.POINTER(wintypes.MSG)], ctypes.c_ssize_t),
    ("PostMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL),
    ("RegisterWindowMessageW", [wintypes.LPCWSTR], wintypes.UINT),
    ("LoadImageW", [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT],
     wintypes.HANDLE),
    ("GetSystemMetrics", [ctypes.c_int], ctypes.c_int),
    ("SetProcessDpiAwarenessContext", [ctypes.c_void_p], wintypes.BOOL),
    ("CreatePopupMenu", [], wintypes.HMENU),
    ("AppendMenuW", [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR], wintypes.BOOL),
    ("TrackPopupMenu", [wintypes.HMENU, wintypes.UINT, *[ctypes.c_int] * 3, wintypes.HWND, ctypes.c_void_p],
     ctypes.c_int),
    ("DestroyMenu", [wintypes.HMENU], wintypes.BOOL),
    ("GetCursorPos", [ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
    ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
    ("MessageBoxW", [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT], ctypes.c_int),
)
_SHELL32 = (("Shell_NotifyIconW", [wintypes.DWORD, ctypes.POINTER(_NotifyIcon)], wintypes.BOOL),)
_KERNEL32 = (("GetModuleHandleW", [wintypes.LPCWSTR], wintypes.HMODULE),)


def _library(name: str, calls: tuple) -> ctypes.CDLL:
    library = ctypes.WinDLL(name, use_last_error=True)
    for call, arguments, result in calls:
        function = getattr(library, call)
        function.argtypes, function.restype = arguments, result
    return library


class Tray:
    """One icon. `menu` is asked for its entries at every click; `on_end` runs when Windows signs out or shuts down."""

    def __init__(self, tip: str, menu: Callable[[], list[Entry]], on_end: Callable[[], None]):
        self._tip, self._menu, self._on_end = tip, menu, on_end
        self._data: _NotifyIcon | None = None
        self._taskbar_created: int | None = None
        self._asking = False  # a menu, or the question one of its entries asks, is open

    def run(self) -> None:
        """Shows the icon and answers its clicks for as long as the process lives. Windows sends a window's messages
        to the thread that made it, so everything here is on the caller's thread."""
        self._user, self._shell = _library("user32", _USER32), _library("shell32", _SHELL32)
        self._user.SetProcessDpiAwarenessContext(-4)  # per monitor, v2: a menu that is not stretched and blurred
        procedure = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)(
            self._on_message)  # kept alive by this frame
        instance = _library("kernel32", _KERNEL32).GetModuleHandleW(None)
        window_class = _WindowClass(proc=ctypes.cast(procedure, ctypes.c_void_p), instance=instance, name="TsumugiTray")
        self._user.RegisterClassW(ctypes.byref(window_class))
        self._taskbar_created = self._user.RegisterWindowMessageW("TaskbarCreated")
        # a hidden normal window: a message-only one is not told that Explorer restarted
        window = self._user.CreateWindowExW(0, "TsumugiTray", self._tip, 0, 0, 0, 0, 0, None, None, instance, None)
        if not window:
            raise ctypes.WinError(ctypes.get_last_error())
        size = self._user.GetSystemMetrics(49)  # SM_CXSMICON
        icon = self._user.LoadImageW(None, str(_ICON), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        self._data = _NotifyIcon(size=ctypes.sizeof(_NotifyIcon), window=window, id=1, flags=1 | 2 | 4,
                                 message=_WM_ICON, icon=icon, tip=self._tip)  # NIF_MESSAGE | NIF_ICON | NIF_TIP
        self._add()
        message = wintypes.MSG()
        while self._user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            self._user.DispatchMessageW(ctypes.byref(message))

    def remove(self) -> None:
        if self._data:
            self._shell.Shell_NotifyIconW(2, ctypes.byref(self._data))  # NIM_DELETE

    def _add(self) -> None:
        if not self._shell.Shell_NotifyIconW(0, ctypes.byref(self._data)):  # NIM_ADD
            logger.warning("Windows did not show the icon; it is tried again when the taskbar starts")

    def _on_message(self, window, message, wparam, lparam) -> int:
        if message == _WM_ICON:
            if lparam & 0xFFFF in (_WM_LBUTTONUP, _WM_RBUTTONUP) and not self._asking:
                self._open_menu(window)
            return 0
        if message == self._taskbar_created and self._data:  # Explorer restarted
            self._add()
            return 0
        if message == _WM_QUERYENDSESSION:
            return 1
        if message == _WM_ENDSESSION:
            if wparam:
                self._on_end()
            return 0
        return self._user.DefWindowProcW(window, message, wparam, lparam)

    def _open_menu(self, window) -> None:
        self._asking = True
        try:
            entries = self._menu()
            menu, user = self._user.CreatePopupMenu(), self._user
            for number, entry in enumerate(entries, 1):
                if entry is None:
                    user.AppendMenuW(menu, 0x800, 0, None)  # MF_SEPARATOR
                else:
                    user.AppendMenuW(menu, 0 if entry[1] else 1, number, entry[0])  # MF_GRAYED
            spot = wintypes.POINT()
            user.GetCursorPos(ctypes.byref(spot))
            user.SetForegroundWindow(window)  # without it, a click elsewhere would not close the menu
            chosen = user.TrackPopupMenu(menu, 0x100 | 0x80 | 0x2, spot.x, spot.y, 0, window, None)  # returns the entry
            user.PostMessageW(window, 0, 0, 0)  # the other half of that rule, from TrackPopupMenu's documentation
            user.DestroyMenu(menu)
            if chosen:
                entries[chosen - 1][1]()
        except Exception:
            logger.exception("a click in the icon's menu failed")
        finally:
            self._asking = False


def confirm(question: str) -> bool:
    """A Yes/No question in front of every window; it starts on No."""
    flags = 0x4 | 0x30 | 0x100 | 0x10000 | 0x40000  # MB_YESNO | ICONWARNING | DEFBUTTON2 | SETFOREGROUND | TOPMOST
    return _library("user32", _USER32).MessageBoxW(None, question, "Tsumugi", flags) == 6  # IDYES


def tell(text: str) -> None:
    _library("user32", _USER32).MessageBoxW(None, text, "Tsumugi", 0x40 | 0x10000 | 0x40000)  # ICONINFORMATION | SETFOREGROUND | TOPMOST


def copy_text(text: str) -> None:
    """Puts ASCII text on the clipboard; the text is not on a command line, where other programs could read it."""
    subprocess.run([Path(os.environ["SystemRoot"], "System32", "clip.exe")], input=text.encode("ascii"), check=True)


def hold_lock(path: Path) -> IO[bytes] | None:
    """The open file that keeps every other start out until this process ends; None while another one holds it."""
    file = path.open("a+b")
    file.seek(0)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return None
    return file
