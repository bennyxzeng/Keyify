"""
startup.py — Manages the "Start Keyify when Windows starts" toggle via the
Windows Registry Run key.

Purpose: Adds/removes a single registry value so Keyify launches automatically
when Windows starts, without leaving stray shortcut files behind.
Documentation: Uses HKEY_CURRENT_USER so no admin rights are required.
Maintenance: Do NOT use sys.executable for the path. Keyify.exe is a Nuitka
onefile build: it unpacks itself into a temporary folder on every run, and
sys.executable points into that folder, which is gone by the next boot.
"""

import os
import sys
import winreg

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_KEY_NAME = "Keyify"


def _compiled_exe_path(containing_dir, argv0):
    """
    Purpose: Works out where the real Keyify.exe is.
    Parameters:
        containing_dir (str) — folder holding the .exe, as reported by Nuitka.
        argv0 (str) — the name Keyify was launched with; from a terminal this
            can be just "Keyify", without a folder or ".exe".
    Returns: str — full path to the .exe.
    """
    name = os.path.basename(argv0)
    if not name.lower().endswith(".exe"):
        name += ".exe"
    return os.path.join(containing_dir, name)


def startup_command():
    """
    Purpose: Builds the command Windows should run at login.
    Returns: str — quoted, so paths containing spaces work.
    """
    compiled = globals().get("__compiled__")  # Only defined in Nuitka builds.
    if compiled is not None:
        parts = [_compiled_exe_path(compiled.containing_dir, sys.argv[0])]
    else:
        main_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        parts = [sys.executable, main_script]
    return " ".join(f'"{part}"' for part in parts) + " --minimized"


def set_start_on_boot(enabled):
    """
    Purpose: Enables or disables Keyify auto-launch at Windows login.
    Parameters: enabled (bool) — True to add the registry entry, False to remove it.
    Returns: None.

    Explanation: main.py also calls this on every launch while the setting is
    on, so the saved path is corrected if the user moves Keyify.exe.
    """
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE)
    try:
        if enabled:
            winreg.SetValueEx(key, RUN_KEY_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_KEY_NAME)
            except FileNotFoundError:
                pass  # Already disabled; nothing to remove.
    finally:
        winreg.CloseKey(key)
