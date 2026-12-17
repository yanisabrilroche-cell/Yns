---
name: trading-bot-journal-review
description: Revue du journal du bot de trading démo (data/journal.jsonl) — statistiques par décision, par setup (ICT, SMT, orderflow, news), par session et par instrument, taux de refus du garde-fou et motifs, taux de réussite, R moyen, espérance, drawdown, erreurs de données et d'API, puis rédaction de leçons concrètes dans lecons.md et propositions d'ajustement de regles.md. À utiliser chaque semaine, après une série de pertes, ou avant de passer TRADING_ENABLED à true.
---

# Revue du journal du bot

Le journal (`data/journal.jsonl`) contient une ligne JSON par événement :
- `event: "decision"` avec `decision`, `guard` (approved, violations),
  `execution` (ok, dry_run, message, fill_price), `account`, `claude`
  (model, usage, stop_reason), `data_errors`.
- `event: "kill_switch"`, `"kill_switch_reset"`, `"cycle_skipped"`,
  `"error"`.

## 1. Charger et résumer

```python
import json, collections
from pathlib import Path

rows = [json.loads(l) for l in Path("data/journal.jsonl").read_text().splitlines() if l.strip()]
dec = [r for r in rows if r.get("event") == "decision"]
actions = collections.Counter(r["decision"]["action"] for r in dec)
refus = collections.Counter(v for r in dec for v in r["guard"]["violations"])
executes = [r for r in dec if (r.get("execution") or {}).get("ok") and not r["execution"]["dry_run"]]
erreurs = [r for r in rows if r.get("event") == "error"]
print(actions, refus.most_common(10), len(executes), len(erreurs))
```

## 2. Indicateurs à calculer

| Indicateur | Lecture |
|---|---|
| Répartition BUY / SELL / CLOSE / HOLD | Trop d'actions = sur-trading ; 100 % HOLD = critères trop stricts ou données absentes |
| Taux de refus du garde-fou et motifs | Si Claude propose souvent des ordres refusés (taille, stop), améliorer le prompt / `lecons.md` |
| Erreurs de données (`data_errors`) | Sources de news ou de calendrier en panne |
| Erreurs API Claude, refus, `max_tokens` | Fiabilité du moteur |
| Coût (somme de `claude.usage`) | Budget |
| Évolution de `account.nav` | Performance |
| Par trade fermé : R obtenu = P&L / risque initial | Espérance = moyenne des R |
| Taux de réussite, gain moyen / perte moyenne | Profil |
| Drawdown max de la NAV | Risque |
| Par session (Asie / Londres / NY, en UTC) | Où le bot est bon ou mauvais |
| Par motif de `raison` (sweep, SMT, FVG, news, CPI…) | Quels setups paient |

Le journal ne lie pas automatiquement l'ouverture et la fermeture d'une
position : reconstituer les trades par instrument (BUY/SELL exécuté → CLOSE
exécuté ou stop touché, visible par la baisse du nombre de positions et la
variation de `balance`).

## 3. Taille d'échantillon

- Moins de 30 trades : **aucune conclusion statistique**, seulement des
  observations de processus (règles suivies ? données présentes ?).
- Comparer à une référence simple (ne rien faire, acheter et conserver)
  avant de croire à un avantage.

## 4. Écrire des leçons

Format d'une leçon dans `lecons.md` (concrète, vérifiable, datée) :

```
- [2026-12-20] Sur 12 décisions BUY prises dans l'heure suivant un CPI US, 9 ont été refusées
  pour blackout ou ont touché le stop. → Ne plus proposer d'ouverture moins de 60 min après un CPI.
- [2026-12-20] Les SMT EUR/GBP en Asie n'ont donné aucun trade gagnant (0/5) → ignorer la SMT hors Londres et New York.
```

Une leçon doit dire **quoi faire différemment**. Supprimer les leçons
contredites par de nouvelles données.

## 5. Proposer des changements de règles

- Ne **jamais** élargir une limite de risque sans données solides
  (≥ 30 trades) et accord explicite de l'utilisateur.
- Les propositions de modification de `regles.md` portent sur le bloc
  YAML et sont présentées comme une proposition, pas appliquées d'office.

## 6. Avant de passer TRADING_ENABLED à true (toujours en démo)

- ≥ 2 semaines de fonctionnement en lecture seule sans erreur bloquante.
- Taux de refus du garde-fou faible et compris.
- Arrêt d'urgence testé (bouton Telegram et `python -m tradingbot stop`).
- Les décisions simulées, rejouées sur les prix réels, ne montrent pas de
  comportement aberrant.
