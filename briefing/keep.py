"""A copy of the private files, still encrypted, and the proof that it opens: the copy is restored in a temporary folder with nothing but the backup password, the way a new computer would, and compared row by row. Only numbers of rows are printed."""
import hashlib
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

from .vault import Locked, Vault


def rows(data: Optional[bytes]) -> Dict[str, tuple]:
    """Each table with its number of rows and a fingerprint of all of them."""
    if not data or not data.startswith(b"SQLite format 3"):
        return {"": (1, hashlib.sha256(data or b"").hexdigest())}
    db, out = sqlite3.connect(":memory:"), {}
    try:
        db.deserialize(data)
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Locked("a file is damaged")
        for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1").fetchall():
            lines = sorted(repr(r) for r in db.execute(f'SELECT * FROM "{t}"'))
            out[t] = (len(lines), hashlib.sha256("\n".join(lines).encode()).hexdigest())
    finally:
        db.close()
    return out


def backup(vault: Vault, into: Path) -> Dict[str, int]:
    """Copies, restores and compares. Raises if anything is not the same; the present files are only read."""
    if not vault.password_file or not (vault.folder / "key.recovery").exists():
        raise Locked("there is no backup password, so a copy could only be opened on this computer. Set backup_password in local/briefing.json.")
    to = Path(into) / f"vault-{time.strftime('%Y%m%d-%H%M%S')}"
    to.mkdir(parents=True)
    for f in [*sorted(vault.folder.glob("*.locked")), vault.folder / "key.recovery"]:  # each file is replaced whole, so a copy is never half of one
        shutil.copy2(f, to / f.name)
    said = {}
    with tempfile.TemporaryDirectory(prefix="merlin-restore-") as d:
        new = Path(d) / "vault"
        shutil.copytree(to, new)
        Vault.recover(new, vault.password_file)
        there = Vault(new)
        for f in sorted(to.glob("*.locked")):
            here = Vault.__new__(Vault)  # the copy, read with this computer's own key
            here.folder, here._key = to, vault._key
            a, b = rows(here.read(f.stem)), rows(there.read(f.stem))
            if a != b:
                raise Locked(f"{f.stem} did not come back the same")
            said[f.stem] = sum(n for n, _ in b.values())
    said["at"] = str(to)
    return said
