"""
conftest.py — Lets the tests run on any OS, without touching the real machine.

Keyify's hotkey and registry modules only exist on Windows. Both are replaced
with fakes everywhere (including on Windows), so running the tests never
registers real hotkeys or edits the real registry.
"""

import sys
import types

import pytest


class FakeRegistry(types.ModuleType):
    """In-memory stand-in for the parts of winreg that startup.py uses."""

    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = 1
    KEY_READ = 2
    REG_SZ = 1

    def __init__(self):
        super().__init__("winreg")
        self.values = {}

    def OpenKey(self, *args):
        return "key"

    def CloseKey(self, key):
        pass

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = value

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class FakeHotkeys(types.ModuleType):
    """Records registered hotkeys so tests can 'press' them."""

    def __init__(self):
        super().__init__("global_hotkeys")
        self.registered = {}
        self.running = False

    def register_hotkey(self, binding, on_press, on_release):
        if binding in self.registered:
            raise Exception(f"The hotkey [{binding}] is already registered.")
        self.registered[binding] = on_press

    def start_checking_hotkeys(self):
        self.running = True

    def stop_checking_hotkeys(self):
        self.running = False

    def clear_hotkeys(self):
        self.running = False
        self.registered.clear()


_registry = FakeRegistry()
_hotkeys = FakeHotkeys()
sys.modules["winreg"] = _registry
sys.modules["global_hotkeys"] = _hotkeys


@pytest.fixture
def registry():
    _registry.values.clear()
    return _registry


@pytest.fixture
def hotkeys():
    _hotkeys.clear_hotkeys()
    return _hotkeys
