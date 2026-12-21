from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from velindeploy.runner import CommandError


@contextmanager
def deploy_lock(lock_file: Path, *, force: bool = False):
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    if lock_file.exists() and not force:
        content = lock_file.read_text().strip()
        raise CommandError(f"Deploy already running (lock: {lock_file})\n{content}")

    lock_file.write_text(
        f"pid={os.getpid()}\nstarted={datetime.now(timezone.utc).isoformat()}\n"
    )
    try:
        yield
    finally:
        lock_file.unlink(missing_ok=True)
