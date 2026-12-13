"""Tiny Win32 layer (ctypes only): clipboard, synthetic keys, global hotkeys, foreground window info."""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes as W

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_APP = 0x8000
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WH_KEYBOARD_LL = 13
LLKHF_INJECTED = 0x10
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN, VK_RETURN = 0x11, 0x12, 0x10, 0x5B, 0x5C, 0x0D
VK_A, VK_C, VK_V = 0x41, 0x43, 0x56
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", W.DWORD), ("wParamL", W.WORD), ("wParamH", W.WORD)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", W.DWORD), ("scanCode", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]


LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, list(args)


_sig(user32.OpenClipboard, W.BOOL, W.HWND)
_sig(user32.CloseClipboard, W.BOOL)
_sig(user32.EmptyClipboard, W.BOOL)
_sig(user32.GetClipboardData, W.HANDLE, W.UINT)
_sig(user32.SetClipboardData, W.HANDLE, W.UINT, W.HANDLE)
_sig(user32.IsClipboardFormatAvailable, W.BOOL, W.UINT)
_sig(user32.GetClipboardSequenceNumber, W.DWORD)
_sig(kernel32.GlobalAlloc, W.HGLOBAL, W.UINT, ctypes.c_size_t)
_sig(kernel32.GlobalLock, W.LPVOID, W.HGLOBAL)
_sig(kernel32.GlobalUnlock, W.BOOL, W.HGLOBAL)
_sig(kernel32.GlobalFree, W.HGLOBAL, W.HGLOBAL)
_sig(user32.SendInput, W.UINT, W.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_sig(user32.GetAsyncKeyState, W.SHORT, ctypes.c_int)
_sig(user32.GetForegroundWindow, W.HWND)
_sig(user32.SetForegroundWindow, W.BOOL, W.HWND)
_sig(user32.GetWindowTextW, ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
_sig(user32.GetWindowThreadProcessId, W.DWORD, W.HWND, ctypes.POINTER(W.DWORD))
_sig(user32.RegisterHotKey, W.BOOL, W.HWND, ctypes.c_int, W.UINT, W.UINT)
_sig(user32.UnregisterHotKey, W.BOOL, W.HWND, ctypes.c_int)
_sig(user32.GetMessageW, W.BOOL, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
_sig(user32.PostThreadMessageW, W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
_sig(kernel32.OpenProcess, W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
_sig(kernel32.QueryFullProcessImageNameW, W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD))
_sig(kernel32.CloseHandle, W.BOOL, W.HANDLE)
_sig(kernel32.GetCurrentThreadId, W.DWORD)
_sig(user32.SetWindowsHookExW, W.HHOOK, ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD)
_sig(user32.CallNextHookEx, LRESULT, W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM)
_sig(user32.UnhookWindowsHookEx, W.BOOL, W.HHOOK)
_sig(kernel32.GetModuleHandleW, W.HMODULE, W.LPCWSTR)


# ---------------- clipboard ----------------
def _open_clipboard(retries: int = 20) -> bool:
    for _ in range(retries):  # another app may hold it briefly
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def get_clipboard_text() -> str | None:
    if not _open_clipboard():
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str) -> bool:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    if not h:
        return False
    p = kernel32.GlobalLock(h)
    ctypes.memmove(p, data, size)
    kernel32.GlobalUnlock(h)
    if not _open_clipboard():
        kernel32.GlobalFree(h)
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            return False
        return True  # the system owns h now
    finally:
        user32.CloseClipboard()


def clipboard_seq() -> int:
    return user32.GetClipboardSequenceNumber()


# ---------------- keyboard ----------------
# Keys whose scan code has the E0 prefix (End, Home, arrows, Insert, Delete, PgUp/PgDn, right Ctrl/Alt).
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0xA3, 0xA5}


def _key(vk: int, up: bool = False) -> INPUT:
    # Send the hardware scan code too, like a real keyboard: browsers derive KeyboardEvent.code from it,
    # and with wScan=0 the browser extension saw code "" and ignored the hotkey handed over by the PC app.
    flags = (KEYEVENTF_KEYUP if up else 0) | (0x0001 if vk in EXTENDED else 0)  # KEYEVENTF_EXTENDEDKEY
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(wVk=vk, wScan=user32.MapVirtualKeyW(vk, 0) & 0xFF, dwFlags=flags, time=0, dwExtraInfo=0)
    return i


def send_keys(events: list[tuple[int, bool]]) -> None:
    arr = (INPUT * len(events))(*[_key(vk, up) for vk, up in events])
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def chord(*vks: int) -> None:
    """Press keys in order, release in reverse (e.g. chord(VK_CONTROL, VK_A) = Ctrl+A)."""
    send_keys([(vk, False) for vk in vks] + [(vk, True) for vk in reversed(vks)])


def tap(vk: int) -> None:
    send_keys([(vk, False), (vk, True)])


def is_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def wait_modifiers_released(timeout: float = 1.5) -> None:
    """Our Ctrl+A/C/V must not mix with the user's still-held Ctrl+Alt."""
    mods = (VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN)
    end = time.time() + timeout
    while time.time() < end:
        if not any(is_down(m) for m in mods):
            time.sleep(0.03)
            return
        time.sleep(0.015)
    send_keys([(m, True) for m in mods if is_down(m)])  # force-release
    time.sleep(0.03)


# ---------------- windows / processes ----------------
def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def focus(hwnd: int) -> bool:
    if foreground() == hwnd:
        return True
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    return foreground() == hwnd


def window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def process_name(hwnd: int) -> str:
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = W.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


# ---------------- hotkeys ----------------
def register_hotkey(hid: int, mods: int, vk: int) -> bool:
    return bool(user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk))


def unregister_hotkey(hid: int) -> None:
    user32.UnregisterHotKey(None, hid)


def thread_id() -> int:
    return kernel32.GetCurrentThreadId()


def message_loop(on_hotkey, on_app=None) -> None:
    """Blocking GetMessage loop on the calling thread (the one that registered the hotkeys).
    on_app(wparam) receives messages posted with post_app_message (used to switch the Enter hook on and off)."""
    msg = W.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            on_hotkey(int(msg.wParam))
        elif msg.message == WM_APP and on_app:
            on_app(int(msg.wParam))


def post_app_message(tid: int, wparam: int) -> None:
    user32.PostThreadMessageW(tid, WM_APP, wparam, 0)


# ---------------- Enter key hook (optional "Enter key enhances & sends") ----------------
_hooks: dict[int, object] = {}  # hook handle -> callback; the callback must stay alive while hooked


def install_enter_hook(on_enter, vk: int = VK_RETURN) -> int:
    """Low-level keyboard hook that sees the Enter key before any app does. Call it on a thread that runs
    message_loop. on_enter(injected) is called on each Enter press and returns True to swallow the key
    (its key-up is then swallowed too). It must return quickly: Windows skips hooks that take too long.
    vk: tests watch a key nothing uses (F24) instead of Enter."""
    swallowed = [False]

    def proc(code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if k.vkCode == vk:
                if wparam == WM_KEYDOWN:
                    try:
                        swallowed[0] = bool(on_enter(bool(k.flags & LLKHF_INJECTED)))
                    except Exception:  # noqa: BLE001  never break the user's keyboard
                        swallowed[0] = False
                    if swallowed[0]:
                        return 1
                elif wparam == WM_KEYUP and swallowed[0]:
                    swallowed[0] = False
                    return 1
        return user32.CallNextHookEx(None, code, wparam, lparam)

    cb = HOOKPROC(proc)
    h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, cb, kernel32.GetModuleHandleW(None), 0)
    if h:
        _hooks[h] = cb
    return h or 0


def uninstall_hook(h: int) -> None:
    if h:
        user32.UnhookWindowsHookEx(h)
        _hooks.pop(h, None)


def quit_loop(tid: int) -> None:
    user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
