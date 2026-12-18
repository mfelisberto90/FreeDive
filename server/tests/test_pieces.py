import importlib.util
import os
import sys
from pathlib import Path

import pytest

from freedive import opener
from freedive.platforms.x11 import char_keysym, session_problem

LAUNCH = Path(__file__).resolve().parents[1] / "launch.py"
spec = importlib.util.spec_from_file_location("launch", LAUNCH)
launch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launch)


def test_launch_paths_per_os():
    assert launch.home_dir({"FREEDIVE_HOME": "/x"}, "linux") == "/x"
    assert launch.home_dir({"XDG_DATA_HOME": "/d"}, "linux") == os.path.join("/d", "freedive")
    assert launch.home_dir({"LOCALAPPDATA": r"C:\L"}, "win32").endswith("FreeDive")
    assert launch.command({"FREEDIVE_HOME": "/h"}, "linux") == [os.path.join("/h", "venv", "bin", "python"), "-m", "freedive", "mcp"]
    assert launch.command({"FREEDIVE_HOME": "/h"}, "win32")[0].endswith(os.path.join("Scripts", "python.exe"))
    assert launch.command({"FREEDIVE_HOME": "/h"}, "darwin") == [os.path.join("/h", "venv", "bin", "freefall"), "mcp"]
    assert launch.command({"FREEDIVE_HOME": "/h", "FREEDIVE_ENGINE": "freedive"}, "darwin")[1:] == ["-m", "freedive", "mcp"]


def test_launch_explains_a_missing_install(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FREEDIVE_HOME", str(tmp_path))
    monkeypatch.setenv("FREEDIVE_ENGINE", "freedive")
    assert launch.main() == 1
    assert "/freedive:setup" in capsys.readouterr().err


def test_char_keysym():
    assert char_keysym("a") == ord("a")
    assert char_keysym("ç") == 0xE7
    assert char_keysym("€") == 0x010020AC


def test_session_problem():
    assert "Wayland" in session_problem({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"})
    assert "DISPLAY" in session_problem({"XDG_SESSION_TYPE": "x11"})
    assert session_problem({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}) is None


class NoApps(opener.AppIndex):
    def __init__(self, apps=None):
        super().__init__()
        self._apps = apps or {}


def test_open_resolves_urls_folders_and_apps(tmp_path):
    apps = NoApps({"firefox": ("Firefox", "firefox.desktop", "/usr/share/applications/firefox.desktop")})
    assert opener.resolve("https://example.com", apps).kind == "url"
    assert opener.resolve("example.com", apps).value == "https://example.com"
    assert opener.resolve(str(tmp_path), apps).kind == "folder"
    t = opener.resolve("Firefox", apps)
    assert (t.kind, t.value) == ("app", "firefox.desktop")


def test_open_refuses_files_schemes_and_unknown_apps(tmp_path):
    apps = NoApps()
    f = tmp_path / "script.sh"
    f.write_text("echo hi")
    with pytest.raises(opener.OpenError, match="never files"):
        opener.resolve(str(f), apps)
    with pytest.raises(opener.OpenError):
        opener.resolve("file:///etc/passwd", apps)
    with pytest.raises(opener.OpenError, match="no app called"):
        opener.resolve("shutdown", apps)


@pytest.mark.skipif(sys.platform != "linux", reason="desktop files are Linux only")
def test_desktop_entry_parsing(tmp_path):
    entry = tmp_path / "x.desktop"
    entry.write_text("[Desktop Entry]\nType=Application\nName=Text Editor\nExec=gedit\n")
    assert opener._read_desktop(entry) == "Text Editor"
    entry.write_text("[Desktop Entry]\nType=Application\nName=Hidden\nNoDisplay=true\n")
    assert opener._read_desktop(entry) is None
