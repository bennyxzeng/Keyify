import os
import sys
import types

import startup


def test_compiled_app_registers_the_real_exe_not_the_temporary_one(registry, monkeypatch):
    install_dir = os.path.join("C:", "My Apps", "Keyify")
    monkeypatch.setattr(
        startup, "__compiled__", types.SimpleNamespace(containing_dir=install_dir), raising=False
    )
    monkeypatch.setattr(sys, "argv", [os.path.join(install_dir, "Keyify.exe")])
    monkeypatch.setattr(sys, "executable", os.path.join("Temp", "onefile_123", "python.exe"))

    startup.set_start_on_boot(True)

    expected = os.path.join(install_dir, "Keyify.exe")
    assert registry.values["Keyify"] == f'"{expected}" --minimized'


def test_exe_name_is_completed_when_launched_from_a_terminal():
    assert startup._compiled_exe_path("apps", "Keyify") == os.path.join("apps", "Keyify.exe")


def test_running_from_source_registers_python_and_the_script(monkeypatch):
    monkeypatch.setattr(sys, "executable", "python.exe")
    command = startup.startup_command()
    assert command.startswith('"python.exe" "')
    assert command.endswith('main.py" --minimized')


def test_turning_it_off_removes_the_entry_and_is_safe_to_repeat(registry):
    startup.set_start_on_boot(True)
    startup.set_start_on_boot(False)
    startup.set_start_on_boot(False)
    assert "Keyify" not in registry.values
