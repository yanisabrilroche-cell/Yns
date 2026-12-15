"""Journal append-only (JSON Lines) de chaque décision, verdict et exécution."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, entry: dict[str, Any]) -> dict[str, Any]:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), **entry}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        return entry

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out

    def tail(self, n: int = 20) -> list[dict[str, Any]]:
        """Dernières entrées, allégées pour le prompt."""
        keep = ("ts", "decision", "guard", "execution")
        return [{k: e[k] for k in keep if k in e} for e in self.read_all()[-n:]]

    def trades_on(self, day: date) -> int:
        """Nombre d'ouvertures de positions effectivement exécutées ce jour-là (UTC)."""
        n = 0
        for e in self.read_all():
            ex = e.get("execution") or {}
            if (ex.get("ok") and not ex.get("dry_run")
                    and (e.get("decision") or {}).get("action") in ("BUY", "SELL")
                    and e.get("ts", "")[:10] == day.isoformat()):
                n += 1
        return n
