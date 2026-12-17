---
name: ict-liquidity
description: Repérage et lecture de la liquidité selon ICT — buy-side et sell-side liquidity (BSL/SSL), equal highs/lows, plus haut/bas de la veille, de la semaine et des sessions, range asiatique, liquidity sweep / raid / stop hunt, turtle soup, inducement, draw on liquidity. À utiliser pour savoir où sont les stops, vers quel niveau le prix est attiré, et distinguer une prise de liquidité d'une vraie cassure.
---

# Liquidité ICT

Idée centrale : le prix se déplace **d'un pool de liquidité à l'autre**.
Les ordres stop s'accumulent au-dessus des plus hauts (stops des vendeurs +
ordres d'achat sur cassure = **BSL**, buy-side liquidity) et sous les plus
bas (**SSL**, sell-side liquidity). Les gros intervenants ont besoin de
cette liquidité pour exécuter leurs ordres dans le sens opposé.

## 1. Où se trouve la liquidité (par ordre d'importance)

| Niveau | Code | Remarque |
|---|---|---|
| Plus haut / bas du mois précédent | PMH / PML | Liquidité majeure |
| Plus haut / bas de la semaine précédente | PWH / PWL | Cible fréquente d'un profil hebdo |
| Plus haut / bas de la veille | PDH / PDL | Cible intraday n°1 |
| Plus haut / bas de la session asiatique | AH / AL | Souvent pris pendant Londres |
| Plus haut / bas de Londres | LH / LL | Souvent pris pendant New York |
| **Equal highs / equal lows** (EQH / EQL) | « relatively equal » | Liquidité « propre », très attractive |
| Swings LTH/LTL, ITH/ITL | — | Voir `ict-market-structure` |
| Lignes de tendance « parfaites » | Trendline liquidity | Stops sous une oblique touchée 3 fois |

Définition codable d'equal highs : deux swing highs (ou plus) dont l'écart
est ≤ `tolérance` (ex. 0,03 % du prix ou 0,1 × ATR), sans plus haut
supérieur entre les deux.

```python
def equal_levels(levels, tol):
    """levels: liste (index, prix) de swings du même type, triés par index."""
    groups = []
    for i, (ia, pa) in enumerate(levels):
        for ib, pb in levels[i + 1:]:
            if abs(pa - pb) <= tol:
                groups.append((ia, ib, max(pa, pb)))
    return groups
```

## 2. Sweep (prise de liquidité) vs cassure

- **Sweep / raid / stop hunt** : la mèche dépasse le niveau, mais la bougie
  **clôture de retour** dans le range. Les stops ont été déclenchés ; le
  prix repart souvent dans l'autre sens.
- **Cassure réelle (BOS)** : clôture au-delà, suivie d'une acceptation
  (bougies suivantes restent au-delà).
- **Turtle soup** : entrée contraire juste après un sweep d'un plus haut /
  bas évident (PDH, EQH…), stop au-delà de l'extrême du sweep.

```python
def is_sweep(level, candle, side):
    if side == "BSL":
        return candle.high > level and candle.close < level
    return candle.low < level and candle.close > level
```

Confirmation renforcée : sweep **puis** MSS dans le sens opposé avec
déplacement (voir `ict-market-structure`).

## 3. Draw on liquidity (DOL)

Le DOL est le niveau que le prix « cherche » à atteindre. Pour le
déterminer :
1. Lister les pools non pris au-dessus et en dessous (PDH, PDL, EQH, EQL,
   PWH, PWL, FVG HTF non comblés).
2. Le biais (structure HTF + fondamentaux) indique le côté.
3. Le pool le plus proche **dans le sens du biais** est la première cible
   (take profit) ; le suivant est la cible étendue.

Règle : on achète **après** une prise de SSL pour viser la BSL, et
inversement. On ne vend pas juste sous une BSL non prise si le biais est
haussier.

## 4. Inducement

Petit swing interne créé juste avant un PD array : il « attire » les
traders précoces, dont les stops seront pris avant que le prix n'atteigne
le vrai point d'entrée. Pratique : ne pas entrer sur le premier petit
pullback ; attendre que l'inducement soit balayé et que le prix atteigne
le PD array HTF.

## 5. Liquidité et sessions (voir `ict-time-sessions`)

Schéma typique d'une journée haussière (Power of 3) :
1. Asie construit un range (accumulation).
2. Londres balaie l'Asian Low (manipulation, « Judas swing »).
3. New York pousse vers la BSL (PDH / EQH) (distribution).

## 6. Sortie attendue

```
Pools de liquidité EUR_USD (au 2026-12-17 06:00 UTC)
Au-dessus : Asian High 1.0938 | PDH 1.0952 | EQH 1.0961 (×2) | PWH 1.0990
En dessous : Asian Low 1.0912 | PDL 1.0895 | EQL 1.0880
Pris récemment : PDL 1.0895 balayé à 07:15 UTC (mèche 1.0889, clôture 1.0901) → sweep SSL
DOL (biais haussier) : EQH 1.0961, puis PWH 1.0990
```

## 7. Pièges

- Prendre chaque mèche pour un sweep : sans retour rapide (1–3 bougies) et
  sans MSS, ce n'est qu'un mouvement.
- Oublier que la liquidité HTF prime : un sweep M5 au milieu d'un range D1
  a peu de valeur.
- Placer son propre stop exactement sur un niveau évident : mettre le stop
  **au-delà de l'extrême du sweep** avec une marge (spread + 0,1–0,2 ATR).
