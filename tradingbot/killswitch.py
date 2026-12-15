"""Arrêt d'urgence : un simple fichier sur disque, vérifié à chaque cycle et avant chaque ordre."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


class KillSwitch:
    def __init__(self, path: Path):
        self.path = Path(path)

    def is_active(self) -> bool:
        return self.path.exists()

    def activate(self, reason: str = "") -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f"{datetime.now(timezone.utc).isoformat()} {reason}\n", encoding="utf-8")

    def reset(self) -> None:
        self.path.unlink(missing_ok=True)

    def reason(self) -> str:
        return self.path.read_text(encoding="utf-8").strip() if self.is_active() else ""
