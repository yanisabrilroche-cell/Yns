---
name: trading-confluence-checklist
description: Synthèse finale d'une décision de trading qui combine fondamentale (macro, banques centrales, news, calendrier), positionnement (COT, sentiment), intermarchés, structure et liquidité ICT, SMT et orderflow, avec un score de confluence pondéré, des seuils go / no-go, la taille calculée selon regles.md et la réponse JSON du bot (action, instrument, taille, stop, raison). À utiliser pour toute décision BUY / SELL / CLOSE / HOLD du moteur de décision ou pour noter un setup.
---

# Checklist de confluence (décision finale)

Ordre de lecture : **du plus lent au plus rapide**. Les fondamentaux et le
HTF donnent la direction ; ICT, SMT et orderflow donnent le moment.

## 1. Les blocs et leur poids

| Bloc | Skill | Poids | Question |
|---|---|---|---|
| Fondamental | `macro-fundamentals-fx`, `central-bank-analysis` | 25 | Le biais de fond soutient-il le sens du trade ? |
| Événements | `economic-release-trading`, `news-impact-assessment` | Filtre | Une news à fort impact est-elle imminente ou en cours ? |
| Positionnement | `cot-positioning` | 10 | Le sens du trade est-il déjà surchargé ? |
| Intermarchés | `intermarket-analysis` | 10 | Rendements, DXY, risque confirment-ils ? |
| Structure HTF | `ict-market-structure` | 20 | Biais HTF aligné, prix en discount/premium correct ? |
| Liquidité + PD array | `ict-liquidity`, `ict-pd-arrays` | 15 | Sweep préalable, entrée sur FVG/OB, DOL clair ? |
| Temps | `ict-time-sessions` | Filtre | Dans une kill zone ? |
| SMT | `smt-divergence` | 10 | Divergence sur le pool de liquidité ? |
| Orderflow | `orderflow-analysis` | 10 | Absorption / delta confirment ? (0 si données indisponibles, sans pénalité) |

Chaque bloc noté de −1 (contre), 0 (neutre / inconnu), +1 (pour) puis
multiplié par son poids. Score sur 100 (somme des poids des blocs
disponibles, renormalisée).

## 2. Filtres éliminatoires (→ HOLD)

- News à fort impact sur une des deux devises dans ±30 min (le garde-fou
  refusera de toute façon).
- Hors kill zone / hors `heures_trading_utc`.
- Biais fondamental fort **contre** le trade (bloc fondamental = −1 avec
  biais ≤ −4).
- Pas de stop technique logique, ou R:R < 2.
- Risque calculé > `risque_max_par_trade_pct`, ou limite journalière
  atteinte (`trades_max_par_jour`, `perte_max_journaliere_pct`).
- Information majeure non vérifiée en cours (rumeur de niveau C/D avec
  score d'impact ≥ 7).

## 3. Seuils

| Score | Décision | Taille |
|---|---|---|
| ≥ 70 | BUY / SELL | 100 % du risque autorisé |
| 55–69 | BUY / SELL | 50 % du risque autorisé |
| < 55 | HOLD | — |

Position ouverte : `CLOSE` si le score repasse sous 30 dans le sens de la
position, si l'invalidation technique est touchée, ou avant une news à
très fort impact quand la position n'est pas encore protégée par du gain.

## 4. Calcul de taille (cohérent avec tradingbot/guard.py)

```python
def taille(nav, risque_pct, entree, stop, devise_compte, instrument, prix, fraction=1.0):
    base, cot = instrument.split("_")
    conv = 1.0 if devise_compte == cot else (1.0 / prix if devise_compte == base else None)
    if conv is None:
        return 0  # conversion inconnue : le garde-fou refusera
    risque = nav * risque_pct / 100 * fraction
    return int(risque / (abs(entree - stop) * conv))
```
Plafonner à `taille_max_unites`. Le bot passe des ordres au marché :
utiliser le prix actuel (ask pour un achat, bid pour une vente) comme
entrée.

## 5. Format de réponse du bot

Un seul objet JSON, en dernier :

```json
{"action": "BUY", "instrument": "EUR_USD", "taille": 6000, "stop": 1.0884,
 "raison": "Score 78/100. Fondamental +1 (FOMC dovish 16/12, 2 ans US −12 pb). COT EUR 91 (chargé, −1). Intermarchés +1 (DXY −1,1 % 5 j). HTF H4 haussier, discount 69 %. Sweep PDL 1.0895 07:15 UTC + MSS + FVG 1.0898-1.0904 (Londres). SMT : GBP_USD n'a pas pris son PDL. Orderflow indisponible (0). Stop sous sweep, cible EQH 1.0961, R:R 3,5. Pas de news USD avant 13:30 UTC."}
```

`HOLD` : `{"action": "HOLD", "instrument": null, "taille": null, "stop": null, "raison": "Score 48 : biais fondamental neutre, pas de sweep en kill zone. Niveau à surveiller : achat si sweep de 1.0880 puis MSS."}`

## 6. Discipline

- Dans le doute, `HOLD` (principe de `regles.md`).
- Une décision = une seule idée, justifiée par des faits datés et sourcés.
- Le garde-fou en code a le dernier mot : ne jamais chercher à le
  contourner.
