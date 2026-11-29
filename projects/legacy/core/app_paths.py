import os
import sys
from pathlib import Path


def user_data_path(filename, source_directory):
    if not getattr(sys, "frozen", False):
        return Path(source_directory) / filename

    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    directory = base / "MVPSportV2"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / filename
