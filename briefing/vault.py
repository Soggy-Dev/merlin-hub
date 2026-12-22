"""Everything private is kept encrypted: keys, access tokens, money, prices, calendar and place. It is only readable in memory, by the Windows user it belongs to.

One random key locks the files (AES-256-GCM). Windows itself (DPAPI) locks that key to this user on this computer. So that a backup can be opened on
another computer, a second copy of the key is locked with the owner's backup password, if the settings name the file it is in."""
import base64
import json
import os
import sqlite3
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

MARK = b"MERLIN1\n"  # the start of every locked file


class Locked(Exception):
    """The files are there and can't be opened. Nothing is ever written over them then."""


def _dpapi(data: bytes, lock: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]
    buffer, out = ctypes.create_string_buffer(data, len(data)), Blob()
    call = ctypes.windll.crypt32.CryptProtectData if lock else ctypes.windll.crypt32.CryptUnprotectData
    if not call(ctypes.byref(Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))), None, None, None, None, 1, ctypes.byref(out)):  # 1: never ask on the screen
        raise Locked("Windows can’t open the key. It belongs to another user or computer: run `python -m briefing recover`.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


def _seal(key: bytes, name: str, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return MARK + nonce + AESGCM(key).encrypt(nonce, data, name.encode())


def _open(key: bytes, name: str, data: bytes) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not data.startswith(MARK):
        raise Locked(f"{name} is not one of my files.")
    try:
        return AESGCM(key).decrypt(data[len(MARK):len(MARK) + 12], data[len(MARK) + 12:], name.encode())
    except InvalidTag:
        raise Locked(f"{name} can’t be opened: it was changed, or locked with another key.")


def _from_password(password: str, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(password.encode())


def write(file: Path, data: bytes) -> None:
    """All of it or nothing: a power cut leaves the old file."""
    part = file.with_name(file.name + ".part")
    with open(part, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, file)


class Vault:
    """A folder of locked files."""

    def __init__(self, folder: Path, password_file: Optional[Path] = None, copies: Iterable[Path] = ()):
        self.folder, self.password_file, self.copies, self._hold = Path(folder), password_file, [Path(c) for c in copies], None
        self.folder.mkdir(parents=True, exist_ok=True)
        self._key = self._load()
        self._recovery()

    def __repr__(self) -> str:
        return f"Vault({self.folder})"

    def _load(self) -> bytes:
        file = self.folder / "key"
        if file.exists():
            data = file.read_bytes()
            return _dpapi(data, False) if sys.platform == "win32" else data
        if any(self.folder.glob("*.locked")):
            raise Locked("The key is missing, but there are locked files. Run `python -m briefing recover`.")
        key = os.urandom(32)
        self._save_key(key)
        return key

    def _save_key(self, key: bytes) -> None:
        write(self.folder / "key", _dpapi(key, True) if sys.platform == "win32" else key)
        if sys.platform != "win32":  # no DPAPI there: the file system keeps others out
            (self.folder / "key").chmod(0o600)

    def _recovery(self) -> None:
        """The same key, locked with the backup password. Made once, and again when the password changes."""
        file = self.folder / "key.recovery"
        if not self.password_file or not self.password_file.exists():
            return
        password = self.password_file.read_text(encoding="utf-8-sig").strip()
        if len(password) < 12:
            return
        if file.exists():
            try:
                kept = json.loads(file.read_text(encoding="ascii"))
                if _open(_from_password(password, base64.b64decode(kept["salt"])), "key", base64.b64decode(kept["key"])) == self._key:
                    return
            except (Locked, ValueError, KeyError):
                pass
        salt = os.urandom(16)
        write(file, json.dumps({"salt": base64.b64encode(salt).decode(), "key": base64.b64encode(_seal(_from_password(password, salt), "key", self._key)).decode()}).encode())

    @staticmethod
    def recover(folder: Path, password_file: Path) -> str:
        kept = json.loads((Path(folder) / "key.recovery").read_text(encoding="ascii"))
        password = Path(password_file).read_text(encoding="utf-8-sig").strip()
        key = _open(_from_password(password, base64.b64decode(kept["salt"])), "key", base64.b64decode(kept["key"]))
        for file in Path(folder).glob("*.locked"):
            _open(key, file.stem, file.read_bytes())  # proves it before the present key is replaced
        write(Path(folder) / "key", _dpapi(key, True) if sys.platform == "win32" else key)
        return "Recovered. This computer can open the private files again."

    def hold(self) -> bool:
        """Only one program may write here, since each keeps the whole in memory. False: another one does already."""
        if self._hold:
            return True
        f = open(self.folder / "in-use", "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._hold = f
        return True

    def read(self, name: str) -> Optional[bytes]:
        file = self.folder / f"{name}.locked"
        return _open(self._key, name, file.read_bytes()) if file.exists() else None

    def write(self, name: str, data: bytes, precious: bool = False) -> None:
        if not self._hold and not self.hold():
            raise Locked("The briefing is running and keeps these files. Use the hall, or stop the briefing first.")
        file = self.folder / f"{name}.locked"
        locked = _seal(self._key, name, data)
        if precious and file.exists():
            os.replace(file, file.with_suffix(".before"))  # the last state but one, still locked
        write(file, locked)
        if precious:
            for place in self.copies:  # what can't be made again is kept in more than one place at once
                try:
                    place.mkdir(parents=True, exist_ok=True)
                    write(place / file.name, locked)
                    if (self.folder / "key.recovery").exists():
                        write(place / "key.recovery", (self.folder / "key.recovery").read_bytes())
                except OSError:
                    pass


class Keys:
    """Names and secrets. A secret goes in and is used; it is never listed, printed or sent to a page."""

    def __init__(self, vault: Vault):
        self._vault, self._lock = vault, threading.RLock()
        self._all: Dict[str, str] = json.loads(vault.read("keys") or b"{}")

    def __repr__(self) -> str:
        return f"Keys({len(self._all)} kept)"

    def get(self, name: str) -> str:
        return self._all.get(name, "")

    def has(self, name: str) -> bool:
        return bool(self._all.get(name))

    def names(self, start: str = "") -> List[str]:
        return [n for n in self._all if n.startswith(start)]

    def put(self, name: str, value: str) -> None:
        with self._lock:
            new = {**self._all, name: value}
            self._vault.write("keys", json.dumps(new).encode(), precious=True)
            self._all = new

    def drop(self, name: str) -> None:
        with self._lock:
            if name in self._all:
                new = {k: v for k, v in self._all.items() if k != name}
                self._vault.write("keys", json.dumps(new).encode(), precious=True)
                self._all = new


class Shelf:
    """A database that exists in memory only and is written to the vault, locked, after each change."""

    def __init__(self, vault: Vault, name: str, schema: str):
        self._vault, self.name, self._lock, self._deep = vault, name, threading.RLock(), 0
        self._db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level="DEFERRED")
        self._db.row_factory = sqlite3.Row
        data = vault.read(name)
        if data:
            self._db.deserialize(data)
        self._db.execute("PRAGMA secure_delete = ON")  # what is replaced is wiped, not only marked as free
        self._db.executescript(schema)
        self._db.commit()

    @contextmanager
    def open(self):
        with self._lock:
            before, self._deep = self._db.total_changes, self._deep + 1
            try:
                if self._deep > 1:
                    yield self._db
                else:
                    with self._db:
                        yield self._db
                    if self._db.total_changes != before:
                        self._vault.write(self.name, self._db.serialize())
            finally:
                self._deep -= 1

    def all(self, sql: str, *values: Any) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, values)]

    def one(self, sql: str, *values: Any) -> Optional[Dict[str, Any]]:
        return next(iter(self.all(sql, *values)), None)

    def note(self, key: str, value: Any = None) -> Any:
        """Small settings, in a table named `notes`. With a value it is saved, without one it is read."""
        if value is None:
            row = self.one("SELECT value FROM notes WHERE key=?", key)
            return json.loads(row["value"]) if row else None
        with self.open() as db:
            db.execute("INSERT INTO notes VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))
        return value
