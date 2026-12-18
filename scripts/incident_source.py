"""Resolve explicitly selected local incident recordings."""

from pathlib import Path, PureWindowsPath


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE = "source/original.webm"
VIDEO_SUFFIXES = {".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg",
                  ".mpg", ".mts", ".ts", ".webm", ".wmv"}


def source_asset(value):
    """Return a validated repository-relative recording path, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    relative = PureWindowsPath(value)
    if relative.anchor or any(":" in part or part == ".." for part in relative.parts):
        return None
    parts = relative.parts
    if parts[-2:] == ("source", "original.webm"):
        return Path(*parts)
    if len(parts) >= 3 and parts[0] == "source" and relative.suffix.lower() in VIDEO_SUFFIXES:
        return Path(*parts)
    return None


def source_path(shot):
    cwd = Path.cwd().resolve()
    root = REPO_ROOT.resolve()
    if "source" not in shot:
        if cwd == root:
            raise ValueError("An explicit source is required for each incident shot in the shared workspace")
        root = cwd
        relative = Path(SOURCE)
    else:
        relative = source_asset(shot["source"])
        if relative is None:
            raise ValueError("Shot source must be a repository-relative case recording or scoped source/original.webm")
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Shot source escapes its workspace")
    return target
