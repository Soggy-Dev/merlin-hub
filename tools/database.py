"""python tools/database.py backup [folder]     copies M.E.R.L.I.N's database to a file (default: local/backups) and proves that the copy can be restored
python tools/database.py check <file>          restores a copy into a throwaway database and compares it with the real one
python tools/database.py restore <file> --yes  replaces the real database with a copy; the present one is backed up first

Works wherever Docker does. The database keeps running; only `restore` changes it."""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT, BOX, USER, DB = Path(__file__).resolve().parent.parent, os.getenv("MERLIN_DB_CONTAINER", "merlin-postgres"), "merlin", "merlin_hub"


def docker(*args, stdin=None, stdout=subprocess.PIPE) -> str:
    done = subprocess.run(["docker", "exec", *(["-i"] if stdin else []), BOX, *args], stdin=stdin or subprocess.DEVNULL, stdout=stdout, stderr=subprocess.PIPE)
    if done.returncode:
        sys.exit(f"That failed: {done.stderr.decode(errors='replace').strip()[:400]}")
    return (done.stdout or b"").decode()


def counts(db: str) -> dict:
    tables = docker("psql", "-U", USER, "-d", db, "-Atc", "select table_name from information_schema.tables where table_schema='public' order by 1").split()
    return {t: docker("psql", "-U", USER, "-d", db, "-Atc", f'select count(*) || \' \' || coalesce(md5(string_agg(md5(x::text), \'\' order by md5(x::text))), \'\') from "{t}" x').strip() for t in tables}


def load(file: Path, db: str) -> None:
    with open(file, "rb") as f:
        docker("pg_restore", "-U", USER, "-d", db, "--no-owner", "--exit-on-error", stdin=f)


def check(file: Path, before=None) -> bool:
    trial = f"merlin_check_{os.getpid()}"
    docker("createdb", "-U", USER, trial)
    try:
        load(file, trial)
        copy, real = counts(trial), before or counts(DB)
    finally:
        docker("dropdb", "-U", USER, "--if-exists", trial)
    same = copy == real
    print(f"{file.name}: restored {len(copy)} tables, {sum(int(v.split()[0]) for v in copy.values())} rows. " + ("Every row matches." if same else "It differs from the database as it is now in: " + ", ".join(t for t in {*copy, *real} if copy.get(t) != real.get(t))))
    return same


def backup(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"merlin-{time.strftime('%Y%m%d-%H%M%S')}.dump"
    part = file.with_suffix(".part")
    with open(part, "wb") as f:
        docker("pg_dump", "-U", USER, "-Fc", DB, stdout=f)
    part.replace(file)
    return file


def main(a) -> int:
    if a[:1] == ["backup"]:
        now = counts(DB)
        return 0 if check(backup(Path(a[1]) if len(a) > 1 else ROOT / "local/backups"), now) else 1
    if a[:1] == ["check"] and len(a) == 2:
        return 0 if check(Path(a[1])) else 1
    if a[:1] == ["restore"] and len(a) == 3 and a[2] == "--yes":
        file = Path(a[1]).resolve(strict=True)
        print(f"The present database is kept in {backup(ROOT / 'local/backups')}")
        fresh = f"merlin_new_{os.getpid()}"
        docker("createdb", "-U", USER, fresh)
        load(file, fresh)  # complete before anything is replaced
        docker("psql", "-U", USER, "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"select pg_terminate_backend(pid) from pg_stat_activity where datname='{DB}'", "-c", f"alter database {DB} rename to {DB}_old_{os.getpid()}", "-c", f"alter database {fresh} rename to {DB}", "-c", f"drop database {DB}_old_{os.getpid()}")
        print("Restored. Run: docker compose restart backend")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
