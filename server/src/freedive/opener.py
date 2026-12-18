"""`open "..."`: a web page, a folder, or an app from the system's app menu.

Deliberately narrow, like Freefall's own `open`:
- web pages (http, https) and mail drafts (mailto), checked by Freefall's
  link rules; a bare domain such as `example.com` gets `https://`;
- folders that exist (never files: opening a file can run it);
- apps listed in the desktop's menu: `.desktop` entries on Linux, Start menu
  shortcuts on Windows. Never an arbitrary program on PATH.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from freefall.open_links import link_error

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_DOMAIN = re.compile(r"^(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,24}(?:/[^\s\"<>\\]*)?$")
FOLDER_ALIASES = {
    "home": "~",
    "desktop": "DESKTOP",
    "documents": "DOCUMENTS",
    "downloads": "DOWNLOAD",
    "music": "MUSIC",
    "pictures": "PICTURES",
    "videos": "VIDEOS",
}


@dataclass
class Target:
    kind: str  # url | folder | app
    value: str  # the URL, the folder path, or the launcher (desktop id / .lnk path)
    label: str  # what to tell the model
    path: str = ""  # an app's .desktop file (Linux), for `gio launch`


class OpenError(ValueError):
    pass


def _user_folder(key: str) -> Path | None:
    if key == "~":
        return Path.home()
    if sys.platform.startswith("linux"):
        try:
            out = subprocess.run(["xdg-user-dir", key], capture_output=True, text=True, timeout=2)
            p = Path(out.stdout.strip())
            if out.returncode == 0 and p.is_dir() and p != Path.home():
                return p
        except (OSError, subprocess.SubprocessError):
            pass
    fallback = {"DOWNLOAD": "Downloads"}.get(key, key.capitalize())
    p = Path.home() / fallback
    return p if p.is_dir() else None


def resolve(text: str, apps: "AppIndex") -> Target:
    name = text.strip()
    if not name:
        raise OpenError("open needs a name, a folder or a web address")
    if _SCHEME.match(name) and not re.match(r"^[A-Za-z]:[\\/]", name):
        err = link_error(name)
        if err:
            raise OpenError(err)
        return Target("url", name, name)
    if _DOMAIN.match(name) and not apps.find(name):
        url = "https://" + name
        if link_error(url) is None:
            return Target("url", url, url)
    alias = FOLDER_ALIASES.get(name.lower().removesuffix(" folder"))
    if alias:
        folder = _user_folder(alias)
        if folder:
            return Target("folder", str(folder), f"folder {folder.name or folder}")
    path = Path(os.path.expanduser(name))
    if path.is_absolute() or name.startswith("~"):
        if path.is_dir():
            return Target("folder", str(path), f"folder {path}")
        if path.exists():
            raise OpenError("open takes folders, web pages and apps, never files (opening a file can run it)")
        raise OpenError(f"no such folder: {name}")
    app = apps.find(name)
    if app:
        return Target("app", app[1], f"app {app[0]}", app[2])
    raise OpenError(
        f"no app called {name!r} in the app menu. Open it from the desktop instead "
        "(for example press cmd, the Super or Windows key, type its name and press return)"
    )


class AppIndex:
    """Apps the desktop's menu lists: (display name, launcher, file)."""

    def __init__(self) -> None:
        self._apps: dict[str, tuple[str, str, str]] | None = None

    def _scan(self) -> dict[str, tuple[str, str, str]]:
        found: dict[str, tuple[str, str, str]] = {}
        if sys.platform == "win32":
            roots = [
                Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
                Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            ]
            for root in roots:
                if not root.is_dir():
                    continue
                for lnk in root.rglob("*.lnk"):
                    found.setdefault(lnk.stem.lower(), (lnk.stem, str(lnk), str(lnk)))
            return found
        dirs = [os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))]
        dirs += os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
        dirs += ["/var/lib/flatpak/exports/share", str(Path.home() / ".local/share/flatpak/exports/share")]
        for d in dirs:
            root = Path(d) / "applications"
            if not root.is_dir():
                continue
            for desktop in root.rglob("*.desktop"):
                info = _read_desktop(desktop)
                if not info:
                    continue
                desktop_id = str(desktop.relative_to(root)).replace(os.sep, "-")
                for key in {info.lower(), desktop.stem.lower(), desktop.stem.split(".")[-1].lower()}:
                    found.setdefault(key, (info, desktop_id, str(desktop)))
        return found

    def find(self, name: str) -> tuple[str, str, str] | None:
        if self._apps is None:
            self._apps = self._scan()
        return self._apps.get(name.strip().lower())


def _read_desktop(path: Path) -> str | None:
    """The entry's Name, or None when it is hidden or not an application."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    section = re.search(r"^\[Desktop Entry\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if not section:
        return None
    body = section.group(1)

    def field(key: str) -> str | None:
        m = re.search(rf"^{key}\s*=\s*(.*)$", body, re.M)
        return m.group(1).strip() if m else None

    if field("Type") not in (None, "Application"):
        return None
    if (field("NoDisplay") or "").lower() == "true" or (field("Hidden") or "").lower() == "true":
        return None
    return field("Name")


def launch(target: Target) -> None:
    """Start it, detached from FreeDive, with no output on our stdio (that is
    the MCP channel)."""
    if sys.platform == "win32":
        os.startfile(target.value)  # noqa: S606 - URL, folder or Start menu shortcut only
        return
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if target.kind == "app":
        for cmd in (["gtk-launch", target.value], ["gio", "launch", target.path or target.value]):
            try:
                subprocess.Popen(cmd, **quiet)
                return
            except FileNotFoundError:
                continue
        raise OpenError("neither gtk-launch nor gio is installed, so apps cannot be opened by name")
    subprocess.Popen(["xdg-open", target.value], **quiet)
