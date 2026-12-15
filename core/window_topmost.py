"""Keep a Windows window's native topmost state in sync with its settings."""

import os
import sys

if sys.platform == 'win32':
    from ctypes import POINTER, WinDLL, byref, c_int, c_long
    from ctypes.wintypes import BOOL, DWORD, HWND, RECT, UINT

    _user32 = WinDLL('user32')
    _get_style = _user32.GetWindowLongW
    _get_style.argtypes = (HWND, c_int)
    _get_style.restype = c_long
    _set_window_pos = _user32.SetWindowPos
    _set_window_pos.argtypes = (HWND, HWND, c_int, c_int, c_int, c_int, UINT)
    _set_window_pos.restype = BOOL
    _foreground_window = _user32.GetForegroundWindow
    _foreground_window.argtypes = ()
    _foreground_window.restype = HWND
    _get_window = _user32.GetWindow
    _get_window.argtypes = (HWND, UINT)
    _get_window.restype = HWND
    _get_rect = _user32.GetWindowRect
    _get_rect.argtypes = (HWND, POINTER(RECT))
    _get_rect.restype = BOOL
    _get_process = _user32.GetWindowThreadProcessId
    _get_process.argtypes = (HWND, POINTER(DWORD))
    _get_process.restype = DWORD

    GWL_EXSTYLE = -20
    GW_HWNDPREV = 3
    WS_EX_TOPMOST = 0x0008
    HWND_TOPMOST = -1
    HWND_NOTOPMOST = -2
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010


def _foreground_covers_window(hwnd: int) -> bool:
    foreground = _foreground_window()
    if not foreground or foreground == hwnd:
        return False

    process_id = DWORD()
    if not _get_process(foreground, byref(process_id)) or process_id.value == os.getpid():
        return False

    widget_rect, foreground_rect = RECT(), RECT()
    if not (_get_rect(hwnd, byref(widget_rect)) and _get_rect(foreground, byref(foreground_rect))):
        return False
    if (
        max(widget_rect.left, foreground_rect.left) >= min(widget_rect.right, foreground_rect.right)
        or max(widget_rect.top, foreground_rect.top) >= min(widget_rect.bottom, foreground_rect.bottom)
    ):
        return False

    # Even a topmost window can be behind another window in the topmost group.
    seen = {hwnd}
    above = _get_window(hwnd, GW_HWNDPREV)
    while above and above not in seen:
        if above == foreground:
            return True
        seen.add(above)
        above = _get_window(above, GW_HWNDPREV)
    return False


def sync_window_topmost(hwnd: int, enabled: bool) -> None:
    if sys.platform != 'win32':
        return

    is_topmost = bool(_get_style(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
    if is_topmost == enabled and (not enabled or not _foreground_covers_window(hwnd)):
        return

    position = HWND_TOPMOST if enabled else HWND_NOTOPMOST
    _set_window_pos(hwnd, position, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
