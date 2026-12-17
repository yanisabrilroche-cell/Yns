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
    raison: str = ""

    @model_validator(mode="after")
    def _coherence(self) -> "Decision":
        if self.action in ("BUY", "SELL", "CLOSE") and not self.instrument:
            raise ValueError(f"{self.action} exige un instrument")
        if self.instrument:
            self.instrument = self.instrument.upper().replace("/", "_")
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
        "raison": {"type": "string"},
    },
    "required": ["action", "instrument", "taille", "stop", "objectif", "raison"],
    "additionalProperties": False,
}
