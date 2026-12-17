"""Format de la décision renvoyée par Claude."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Decision(BaseModel):
    action: Literal["BUY", "SELL", "HOLD", "CLOSE"]
    instrument: str | None = None
    taille: float | None = Field(default=None, description="Nombre d'unités, toujours positif")
    stop: float | None = Field(default=None, description="Prix du stop-loss")
    objectif: float | None = Field(default=None, description="Prix de l'objectif (take profit)")
    etoiles: int | None = Field(default=None, ge=1, le=5, description="Note du trade selon methode.md")
    theme: str | None = Field(default=None, description="Pari sous-jacent, ex. 'petrole-hausse'")
    raison: str = ""

    @model_validator(mode="after")
    def _coherence(self) -> "Decision":
        if self.action in ("BUY", "SELL", "CLOSE") and not self.instrument:
            raise ValueError(f"{self.action} exige un instrument")
        if self.instrument:
            self.instrument = self.instrument.strip().upper().replace("/", "_")
        if self.theme:
            self.theme = self.theme.strip().lower()
        return self

    @classmethod
    def hold(cls, raison: str) -> "Decision":
        return cls(action="HOLD", raison=raison)


DECISION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["BUY", "SELL", "HOLD", "CLOSE"]},
        "instrument": {"type": ["string", "null"]},
        "taille": {"type": ["number", "null"]},
        "stop": {"type": ["number", "null"]},
        "objectif": {"type": ["number", "null"]},
        "etoiles": {"type": ["integer", "null"], "minimum": 1, "maximum": 5},
        "theme": {"type": ["string", "null"]},
        "raison": {"type": "string"},
    },
    "required": ["action", "instrument", "taille", "stop", "objectif", "etoiles", "theme", "raison"],
    "additionalProperties": False,
}
