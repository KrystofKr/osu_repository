"""Výhradní zápis do projektu a platnost aktivního společného běhu."""

from contextlib import contextmanager
from datetime import UTC, datetime
import os
from pathlib import Path

from .io import read_json, write_json


@contextmanager
def project_lock(root: Path):
    lock = root / ".cache/run.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = lock.open("x", encoding="utf-8")
    except FileExistsError as error:
        raise ValueError("Projekt už má zámek běhu v .cache/run.lock.") from error
    try:
        with stream:
            stream.write(f"pid={os.getpid()}\n")
        yield
    finally:
        lock.unlink(missing_ok=True)


def invalidate_active_run(root: Path, operation: str) -> None:
    """Pod zámkem označí předchozí manifest před prvním dílčím přepisem."""
    path = root / "outputs/metadata.json"
    if not path.exists():
        return
    metadata = read_json(path)
    if not isinstance(metadata, dict):
        raise ValueError("Aktivní metadata nejsou JSON objekt; výstupy nebyly přepsány.")
    if metadata.get("status") == "complete":
        metadata.update({"status": "invalidated", "invalidated_by": operation,
                         "invalidated_utc": datetime.now(UTC).isoformat()})
        write_json(path, metadata)
