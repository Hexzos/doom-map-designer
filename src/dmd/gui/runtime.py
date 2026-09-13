"""Small platform boundary for source and frozen GUI execution."""

from __future__ import annotations

from pathlib import Path
import logging
import sys

from PySide6.QtCore import QStandardPaths


def is_frozen() -> bool:
    return bool(getattr(sys,"frozen",False) or "__compiled__" in globals())


def application_root() -> Path:
    if is_frozen():return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def resource_path(relative: str | Path) -> Path:
    return application_root()/relative


def user_data_directory() -> Path:
    value=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    path=Path(value);path.mkdir(parents=True,exist_ok=True);return path


def configure_logging(diagnostic=False) -> Path:
    path=user_data_directory()/"dmd.log"
    logging.basicConfig(filename=path,level=logging.DEBUG if diagnostic else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s",force=True)
    return path
