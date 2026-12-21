from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ReleaseRecord:
    id: str
    sha: str
    status: str
    started_at: str
    finished_at: str | None = None
    backup_path: str | None = None
    log_path: str | None = None
    message: str | None = None


@dataclass
class DeployState:
    current_release: str | None = None
    previous_release: str | None = None
    previous_sha: str | None = None
    current_backup: str | None = None
    history: list[ReleaseRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_release": self.current_release,
            "previous_release": self.previous_release,
            "previous_sha": self.previous_sha,
            "current_backup": self.current_backup,
            "history": [asdict(h) for h in self.history[-50:]],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeployState:
        history = [
            ReleaseRecord(**row)
            for row in data.get("history", [])
            if isinstance(row, dict)
        ]
        return cls(
            current_release=data.get("current_release"),
            previous_release=data.get("previous_release"),
            previous_sha=data.get("previous_sha"),
            current_backup=data.get("current_backup"),
            history=history,
        )


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> DeployState:
        if not self.path.is_file():
            return DeployState()
        return DeployState.from_dict(json.loads(self.path.read_text()))

    def save(self, state: DeployState) -> None:
        self.path.write_text(json.dumps(state.to_dict(), indent=2) + "\n")
