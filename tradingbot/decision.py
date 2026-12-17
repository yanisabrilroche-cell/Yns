"""Moteur de décision : interroge Claude (avec recherche web) et renvoie une Decision.

Toute réponse inexploitable (refus, JSON invalide, erreur API) devient un HOLD :
le bot ne trade jamais « par défaut ».
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import anthropic
from pydantic import ValidationError

from .models import Decision

log = logging.getLogger(__name__)

MAX_CONTINUATIONS = 5

SYSTEM_PROMPT = """Tu es le moteur de décision d'un bot de trading qui opère sur un compte de DÉMONSTRATION.

À chaque cycle tu reçois : l'état du compte, les positions, les prix, les 24
dernières bougies H1, une analyse calculée en code (structure D1/H1/M15, BOS/CHoCH,
premium/discount, FVG, niveaux de session, liquidité, kill zones actives en heure
de New York, corrélations et divergences SMT), des titres de news, le calendrier
économique à venir, et la fin du journal des décisions précédentes. Tu peux
utiliser la recherche web pour vérifier l'actualité récente et les fondamentaux
qui concernent les instruments.

L'analyse calculée est fiable pour les niveaux et les faits de prix : ne les
recalcule pas, appuie-toi dessus. Ton rôle est de juger la confluence entre
fondamentale, liquidité, structure et timing en suivant methode.md.

Tu proposes UNE seule décision. Un garde-fou en code vérifiera ta décision contre
les règles ci-dessous et refusera tout ordre non conforme : respecte-les
scrupuleusement (taille, stop, risque, heures, blackout news).

Réponds en terminant par un unique objet JSON, sans texte après, de la forme :
{"action": "BUY|SELL|HOLD|CLOSE", "instrument": "EUR_USD" ou null,
 "taille": nombre d'unités (entier positif) ou null, "stop": prix ou null,
 "objectif": prix du take profit ou null,
 "raison": "justification concise en français"}

- BUY/SELL : ouvrir une position (instrument, taille, stop et objectif obligatoires).
- CLOSE : fermer la position ouverte sur l'instrument.
- HOLD : ne rien faire (instrument, taille, stop, objectif à null).
Dans la raison d'un BUY/SELL, cite le score de confluence et les éléments clés.

=== regles.md ===
{rules}

=== methode.md ===
{methode}

=== lecons.md ===
{lessons}
"""

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Extrait le dernier objet JSON d'un texte (bloc ```json``` ou accolades brutes)."""
    fences = _JSON_FENCE.findall(text)
    if fences:
        return json.loads(fences[-1])
    end = text.rfind("}")
    if end == -1:
        raise ValueError("aucun objet JSON dans la réponse")
    depth = 0
    for i in range(end, -1, -1):
        if text[i] == "}":
            depth += 1
        elif text[i] == "{":
            depth -= 1
            if depth == 0:
                return json.loads(text[i:end + 1])
    raise ValueError("JSON mal formé dans la réponse")


def parse_decision(text: str) -> Decision:
    try:
        return Decision.model_validate(extract_json(text))
    except (ValueError, ValidationError) as exc:
        return Decision.hold(f"réponse de Claude inexploitable : {exc}"[:500])


def build_user_message(snapshot: dict, journal_tail: list[dict]) -> str:
    return (
        "=== Instantané du marché ===\n"
        + json.dumps(snapshot, ensure_ascii=False, default=str)
        + "\n\n=== Journal (décisions récentes, de la plus ancienne à la plus récente) ===\n"
        + json.dumps(journal_tail, ensure_ascii=False, default=str)
        + "\n\nQuelle est ta décision pour ce cycle ?"
    )


class DecisionEngine:
    def __init__(self, client: anthropic.Anthropic | None = None, model: str = "claude-opus-5-5",
                 effort: str = "high", max_searches: int = 5):
        self.client = client or anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.max_searches = max_searches

    def decide(self, rules_md: str, lessons_md: str, snapshot: dict, journal_tail: list[dict],
               methode_md: str = "") -> tuple[Decision, dict]:
        """Renvoie (décision, métadonnées pour le journal)."""
        system = (SYSTEM_PROMPT.replace("{rules}", rules_md).replace("{methode}", methode_md or "(aucune)")
                  .replace("{lessons}", lessons_md))
        messages: list[dict] = [{"role": "user", "content": build_user_message(snapshot, journal_tail)}]
        meta: dict[str, Any] = {"model": self.model}

        try:
            response = None
            for _ in range(MAX_CONTINUATIONS + 1):
                response = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                    messages=messages,
                    tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": self.max_searches}],
                    thinking={"type": "adaptive"},
                    output_config={"effort": self.effort},
                    # Si le modèle refuse, l'API rejoue la requête sur un modèle de repli.
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                if response.stop_reason != "pause_turn":
                    break
                messages.append({"role": "assistant", "content": response.content})
        except anthropic.APIConnectionError as exc:
            return Decision.hold(f"API Claude injoignable : {exc}"), {**meta, "error": str(exc)}
        except anthropic.RateLimitError as exc:
            return Decision.hold("API Claude : limite de débit"), {**meta, "error": str(exc)}
        except anthropic.APIStatusError as exc:
            return Decision.hold(f"API Claude : erreur {exc.status_code}"), {**meta, "error": str(exc)}

        meta.update({
            "request_id": getattr(response, "_request_id", None),
            "served_by": getattr(response, "model", None),
            "stop_reason": response.stop_reason,
            "usage": {"input": response.usage.input_tokens, "output": response.usage.output_tokens},
        })

        if response.stop_reason == "refusal":
            cat = getattr(getattr(response, "stop_details", None), "category", None)
            return Decision.hold(f"Claude a décliné la demande ({cat})"), meta
        if response.stop_reason == "pause_turn":
            return Decision.hold("recherche web non terminée après plusieurs reprises"), meta
        if response.stop_reason == "max_tokens":
            return Decision.hold("réponse tronquée (max_tokens)"), meta

        text = "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        meta["raw_text"] = text[-4000:]
        return parse_decision(text), meta
