---
name: ict-trade-model
description: Modèle de trade ICT complet de bout en bout — analyse top-down, biais journalier, draw on liquidity, attente de la kill zone, sweep + MSS + FVG (modèle 2022), Silver Bullet, OTE, turtle soup, gestion du trade et checklist go/no-go, avec traduction en décision JSON compatible avec le bot (action, instrument, taille, stop, raison) et regles.md. À utiliser pour évaluer ou construire un setup ICT concret.
---

# Modèle de trade ICT (de l'analyse à l'ordre)

Ce skill assemble les autres : `ict-market-structure`, `ict-liquidity`,
`ict-pd-arrays`, `ict-time-sessions`, et en confluence `smt-divergence`,
`orderflow-analysis`, `macro-fundamentals-fx`, `economic-release-trading`.

## Étape 1 — Contexte HTF (hebdo / journalier)

- Structure externe D1/H4 et dealing range → biais.
- Draw on liquidity hebdo et journalier (PWH/PWL, PDH/PDL, FVG D1 non
  comblés).
- Fondamentaux : le biais technique est-il soutenu par les taux, la
  banque centrale, la surprise macro récente ? (voir
  `macro-fundamentals-fx`). En cas de contradiction forte → réduire la
  taille ou `HOLD`.
- Calendrier : news à fort impact aujourd'hui ? (voir
  `economic-release-trading`).

## Étape 2 — Biais du jour

Haussier si : structure HTF haussière **et** prix en discount du dealing
range **et** DOL au-dessus non pris. Baissier : symétrique. Sinon :
**pas de biais = pas de trade**.

## Étape 3 — Attendre le temps

Ne rien faire hors kill zone (Londres, New York) ou fenêtre Silver Bullet.

## Étape 4 — Le déclencheur (modèle 2022 / « market maker » simplifié)

Pour un achat :
1. Le prix **balaie une SSL** (Asian low, PDL, EQL) pendant la kill zone.
2. Il produit un **MSS haussier** : clôture au-dessus du swing high qui
   précède le sweep, avec **déplacement**.
3. Le déplacement laisse un **FVG** (et/ou un OB) en discount de la
   nouvelle jambe.
4. **Entrée** au retour dans le FVG (bord, ou CE), idéalement dans l'OTE.
5. **Stop** sous le plus bas du sweep + marge.
6. **Cible** : la BSL la plus proche (PDH, EQH), puis le DOL.

Vente : symétrique.

### Variantes
- **Silver Bullet** : même logique, restreinte à la fenêtre d'une heure.
- **Turtle soup** : entrée directe après le sweep d'un niveau évident, sans
  attendre le FVG (plus risqué).
- **OTE classique** : après un BOS HTF, entrée limite à 62–79 % de la jambe.
- **Confirmation SMT** : le sweep n'est fait que par un des deux actifs
  corrélés (voir `smt-divergence`) → signal renforcé.

## Étape 5 — Checklist go / no-go

| # | Critère | Obligatoire |
|---|---|---|
| 1 | Biais HTF clair, dans le sens du trade | Oui |
| 2 | Entrée en discount (achat) / premium (vente) | Oui |
| 3 | Prise de liquidité préalable | Oui |
| 4 | MSS avec déplacement et FVG/OB | Oui |
| 5 | Dans une kill zone / Silver Bullet | Oui |
| 6 | Pas de news à fort impact dans ±30 min (règle du garde-fou) | Oui |
| 7 | R:R ≥ 2 sur la première cible | Oui |
| 8 | Confluence SMT | Bonus |
| 9 | Orderflow confirme (absorption au sweep, delta qui se retourne) | Bonus |
| 10 | Fondamentaux alignés | Bonus (fort) |
| 11 | Risque ≤ `risque_max_par_trade_pct` de `regles.md` | Oui (le garde-fou refusera sinon) |

Score : les 8 obligatoires doivent être vrais ; chaque bonus augmente la
confiance. Un seul obligatoire manquant → `HOLD`.

## Étape 6 — Taille de position

```
risque_monnaie = NAV × risque_max_par_trade_pct / 100
distance_stop  = |entrée − stop|
taille_unites  = floor(risque_monnaie / (distance_stop × taux_conversion))
```
`taux_conversion` = 1 si la devise du compte est la devise de cotation ;
1/prix si c'est la devise de base (voir `tradingbot/guard.py`). Plafonner à
`taille_max_unites`.

## Étape 7 — Gestion

- Prise partielle à la cible 1, stop au point d'entrée ensuite (le bot
  actuel ne gère qu'un stop fixe : à ajouter au besoin).
- Sortie si le prix clôture au-delà du FVG d'entrée dans le mauvais sens
  (invalidation), ou en fin de kill zone sans progression.
- Pas de nouvelle entrée après 2 pertes dans la journée.

## Étape 8 — Traduction pour le bot

Le moteur de décision attend :

```json
{"action": "BUY", "instrument": "EUR_USD", "taille": 6000, "stop": 1.0884,
 "raison": "ICT 2022 : sweep PDL 1.0895 à 07:15 UTC (Londres), MSS haussier 07:30 avec FVG 1.0898-1.0904 ; entrée CE 1.0901 en OTE 70 %, stop sous sweep, cible EQH 1.0961 (R:R 3,5). SMT : GBP_USD n'a pas pris son PDL. Pas de news USD avant 13:30 UTC."}
```

Le bot n'envoie que des ordres au marché : si le prix n'est pas encore dans
la zone d'entrée, répondre `HOLD` et noter le niveau dans `raison` ; le
cycle suivant réévaluera.

## Pièges

- Trader le modèle sans biais HTF : c'est la première cause d'échec.
- Entrer sur le déplacement au lieu d'attendre le retour.
- Déplacer le stop pour « laisser respirer ».
- Croire qu'un modèle discrétionnaire a un avantage prouvé : journaliser
  chaque setup (voir `trading-bot-journal-review`) et mesurer.
