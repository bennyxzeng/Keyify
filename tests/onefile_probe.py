"""
onefile_probe.py — Compiled by CI to check the startup path in a real build.

Unit tests can only imitate Nuitka's onefile behaviour. This prints the startup
command from inside a real onefile .exe, and CI compares it with the .exe's
actual location. Not collected by pytest.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import startup

print(startup.startup_command())
