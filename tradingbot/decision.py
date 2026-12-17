"""Moteur de décision : interroge Claude (avec recherche web) et renvoie une Decision.

Toute réponse inexploitable (refus, JSON invalide, erreur API) devient un HOLD :
le bot ne trade jamais « par défaut ».
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable

import anthropic
from pydantic import ValidationError

from .models import Decision

log = logging.getLogger(__name__)

MAX_CONTINUATIONS = 5
MAX_TOOL_CALLS = 8  # analyses d'instruments à la demande par cycle

ANALYSE_TOOL = {
    "name": "analyser_instrument",
    "description": (
        "Analyse un instrument hors de la liste surveillée : prix, structure ICT D1/H1/M15, "
        "FVG, niveaux de session, 10 dernières bougies journalières, variation sur 30 jours, "
        "ouverture du marché et, pour une action, liquidité (volume moyen en dollars, négociable). "
        "Instruments : action ou ETF US par son ticker (XOM, LMT, FRO, USO), forex ou métal "
        "(EUR_USD, XAU_USD), crypto (BTC_USD). Utilise-le pour vérifier un candidat avant d'en "
        f"proposer l'achat. {MAX_TOOL_CALLS} appels au maximum par cycle."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"instrument": {"type": "string", "description": "Ticker ou paire, ex. XOM ou XAU_USD"}},
        "required": ["instrument"],
    },
}

SYSTEM_PROMPT = """Tu es le moteur de décision d'un bot de trading qui opère sur des comptes de DÉMONSTRATION.
Il peut trader le forex, l'or et l'argent, la crypto (BTC, ETH) et les actions et ETF américains.

À chaque cycle tu reçois : l'état du compte, les positions, les prix de la liste
surveillée, les 24 dernières bougies H1, une analyse calculée en code (structure
D1/H1/M15, BOS/CHoCH, premium/discount, FVG, niveaux de session, liquidité, kill
zones actives en heure de New York, corrélations et divergences SMT), des titres
de news, le calendrier économique à venir, et la fin du journal des décisions
précédentes.

Tu disposes de deux outils :
- la recherche web, pour l'actualité, les événements géopolitiques et les
  fondamentaux (sources fiables, dates vérifiées) ;
- analyser_instrument, pour obtenir prix et analyse de n'importe quelle action,
  ETF, paire ou crypto hors de la liste surveillée. Vérifie toujours un candidat
  avec cet outil avant d'en proposer l'achat : n'invente jamais un prix.

L'analyse calculée est fiable pour les niveaux et les faits de prix : ne les
recalcule pas, appuie-toi dessus. Ton rôle est de juger, en suivant methode.md :
l'impact des événements, la chaîne de conséquences entre marchés, et la note
(étoiles) de chaque trade.

Tu proposes UNE seule décision. Un garde-fou en code vérifiera ta décision contre
les règles ci-dessous et refusera tout ordre non conforme : respecte-les
scrupuleusement (note minimale, taille, stop, objectif, risque par note et par
thème, exposition, horaires, blackout news).

Réponds en terminant par un unique objet JSON, sans texte après, de la forme :
{"action": "BUY|SELL|HOLD|CLOSE", "instrument": "EUR_USD", "XAU_USD", "BTC_USD", "XOM"... ou null,
 "taille": nombre d'unités ou null (actions : nombre entier d'actions ; crypto : décimales permises),
 "stop": prix ou null, "objectif": prix du take profit ou null,
 "etoiles": note de 1 à 5 selon methode.md ou null,
 "theme": pari sous-jacent en minuscules, ex. "petrole-hausse", "or-refuge", "usd-baisse", ou null,
 "raison": "justification concise en français"}

- BUY/SELL : ouvrir une position (instrument, taille, stop, objectif, etoiles et theme obligatoires).
- CLOSE : fermer la position ouverte sur l'instrument.
- HOLD : ne rien faire (les autres champs à null). Dans le doute, HOLD.
Dans la raison d'un BUY/SELL, cite les critères de la grille validés, le catalyseur et le R:R.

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
                 effort: str = "high", max_searches: int = 5,
                 tool_handler: Callable[[str], dict] | None = None):
        self.client = client or anthropic.Anthropic()
        self.tool_handler = tool_handler  # exécute analyser_instrument (fourni par le bot)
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

        tools: list[dict] = [{"type": "web_search_20260318", "name": "web_search", "max_uses": self.max_searches}]
        if self.tool_handler:
            tools.append(ANALYSE_TOOL)
        tool_calls: list[str] = []

        try:
            response = None
            for _ in range(MAX_CONTINUATIONS + MAX_TOOL_CALLS + 1):
                response = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                    messages=messages,
                    tools=tools,
                    thinking={"type": "adaptive"},
                    output_config={"effort": self.effort},
                    # Si le modèle refuse, l'API rejoue la requête sur un modèle de repli.
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                if response.stop_reason == "pause_turn":
                    messages.append({"role": "assistant", "content": response.content})
                    continue
                if response.stop_reason == "tool_use" and self.tool_handler:
                    messages.append({"role": "assistant", "content": response.content})
                    messages.append({"role": "user", "content": self._run_tools(response.content, tool_calls)})
                    continue
                break
        except anthropic.APIConnectionError as exc:
            return Decision.hold(f"API Claude injoignable : {exc}"), {**meta, "error": str(exc)}
        except anthropic.RateLimitError as exc:
            return Decision.hold("API Claude : limite de débit"), {**meta, "error": str(exc)}
        except anthropic.APIStatusError as exc:
            return Decision.hold(f"API Claude : erreur {exc.status_code}"), {**meta, "error": str(exc)}

        if tool_calls:
            meta["analyses"] = tool_calls
        meta.update({
            "request_id": getattr(response, "_request_id", None),
            "served_by": getattr(response, "model", None),
            "stop_reason": response.stop_reason,
            "usage": {"input": response.usage.input_tokens, "output": response.usage.output_tokens},
        })

        if response.stop_reason == "refusal":
            cat = getattr(getattr(response, "stop_details", None), "category", None)
            return Decision.hold(f"Claude a décliné la demande ({cat})"), meta
        if response.stop_reason in ("pause_turn", "tool_use"):
            return Decision.hold("recherche non terminée après plusieurs reprises"), meta
        if response.stop_reason == "max_tokens":
            return Decision.hold("réponse tronquée (max_tokens)"), meta

        text = "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        meta["raw_text"] = text[-4000:]
        return parse_decision(text), meta

    def _run_tools(self, content, tool_calls: list[str]) -> list[dict]:
        """Exécute les appels analyser_instrument et renvoie les tool_result."""
        results = []
        for block in content:
            if getattr(block, "type", None) != "tool_use":
                continue
            inst = str((getattr(block, "input", None) or {}).get("instrument", ""))
            if block.name != ANALYSE_TOOL["name"]:
                out, err = {"erreur": f"outil inconnu {block.name}"}, True
            elif len(tool_calls) >= MAX_TOOL_CALLS:
                out, err = {"erreur": f"limite de {MAX_TOOL_CALLS} analyses atteinte : décide maintenant"}, True
            else:
                tool_calls.append(inst)
                try:
                    out = self.tool_handler(inst)
                except Exception as exc:  # le handler ne doit jamais faire tomber le cycle
                    out = {"erreur": str(exc)[:300]}
                err = "erreur" in out
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": json.dumps(out, ensure_ascii=False, default=str), "is_error": err})
        return results
