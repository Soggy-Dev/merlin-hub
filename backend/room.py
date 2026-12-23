"""How much this hub may keep on the disk. Everything that saves a file asks here first, so that uploads can never fill the drive
that a simulation is writing to: there is a limit for all stored files together, and a part of the disk that always stays free."""
import os
import shutil

import artifacts

MB, GB = 1024**2, 1024**3
KEEP_FREE_BYTES = int(float(os.getenv("MERLIN_UPLOAD_KEEP_FREE_GB") or 20) * GB)
TOTAL_BYTES = int(float(os.getenv("MERLIN_UPLOAD_TOTAL_GB") or 25) * GB)


class NoRoom(Exception):
    """Nothing was saved, and why."""


def say(size: float) -> str:
    return f"{size / GB:.1f} GB" if size >= GB else f"{size / MB:.1f} MB"


def used() -> int:
    """Bytes in all files the hub keeps: of entries, also those in the trash, unfinished ones and hand-offs."""
    total = 0
    for root in {artifacts.UPLOAD_ROOT, artifacts.HANDOFF_ROOT}:
        for folder, _, names in os.walk(root):
            for name in names:
                try:
                    total += os.stat(os.path.join(folder, name), follow_symlinks=False).st_size
                except OSError:  # deleted a moment ago
                    pass
    return total


def check(coming: int) -> None:
    """Raises if `coming` more bytes don't fit."""
    if shutil.disk_usage(artifacts.UPLOAD_ROOT).free - coming < KEEP_FREE_BYTES:
        raise NoRoom(f"There is not enough room: {say(KEEP_FREE_BYTES)} of the disk must stay free. Nothing was saved.")
    if coming and (have := used()) + coming > TOTAL_BYTES:
        raise NoRoom(f"MERLIN's storage is full: {say(have)} of {say(TOTAL_BYTES)} is used. Nothing was saved. Old entries can be deleted and the trash emptied to make room.")
