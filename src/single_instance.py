"""
single_instance.py — Makes sure only one copy of Keyify runs at a time.

Purpose: Two copies would both react to every hotkey, so "next" would skip two
tracks and play/pause would cancel itself out.
Documentation: Uses a named Windows mutex. Windows releases it when the process
ends, even after a crash, so it can't get stuck the way a lock file can.
"""

import ctypes

MUTEX_NAME = "Local\\Keyify-SingleInstance"  # "Local" = per signed-in user session.
ERROR_ACCESS_DENIED = 5  # The other copy runs as administrator.
ERROR_ALREADY_EXISTS = 183
MB_ICONINFORMATION = 0x40

_mutex = None  # Kept for the life of the process; closing it would free the name.


def _create_mutex():
    """Purpose: Asks Windows for the mutex. Returns: (handle, error code)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return handle, ctypes.get_last_error()


def is_first_copy():
    """Purpose: Claims the mutex. Returns: bool — False if Keyify is already running."""
    global _mutex
    _mutex, error = _create_mutex()
    return error not in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED)


def tell_user_already_running():
    """Purpose: Explains why nothing opened when Keyify is started a second time."""
    ctypes.windll.user32.MessageBoxW(
        None,
        "Keyify is already running. Look for its icon in the system tray, near the clock.",
        "Keyify",
        MB_ICONINFORMATION,
    )
