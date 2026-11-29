"""Compatibility imports for the original desktop application."""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    workspace = str(Path(__file__).resolve().parents[3])
    if workspace not in sys.path:
        sys.path.insert(0, workspace)

from projects.shared.scheduling import (
    create_bracket,
    extract_weight,
    generate_schedule,
    get_local_ip,
    get_wrestler_club,
)

__all__ = [
    "create_bracket",
    "extract_weight",
    "generate_schedule",
    "get_local_ip",
    "get_wrestler_club",
]
