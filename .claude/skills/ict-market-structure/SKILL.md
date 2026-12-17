---
name: ict-market-structure
description: Analyse de la structure de marché selon la méthode ICT (Inner Circle Trader) — points swing, BOS, CHoCH / MSS, structure interne et externe, dealing range, premium / discount, biais directionnel multi-unités de temps. À utiliser pour déterminer le biais haussier ou baissier d'un instrument, repérer une cassure ou un changement de structure, ou définir ces notions de façon objective et codable pour le bot.
---

# Structure de marché ICT

La structure est le socle de toute analyse ICT : on ne cherche un PD array
(order block, FVG…) **que dans le sens du biais** donné par la structure, et
**en zone de discount pour acheter / premium pour vendre**.

## 1. Points swing (définition objective)

Une bougie `i` est un **swing high** si son plus haut est strictement
supérieur aux plus hauts des `n` bougies de chaque côté ; idem pour un
**swing low** avec les plus bas. ICT utilise implicitement `n = 1`
(fractale à 3 bougies) pour la structure courte, et `n = 2` à `3` pour une
structure plus robuste.

```python
def swings(highs, lows, n=2):
    sh, sl = [], []
    for i in range(n, len(highs) - n):
        if all(highs[i] > highs[i - k] and highs[i] > highs[i + k] for k in range(1, n + 1)):
            sh.append(i)
        if all(lows[i] < lows[i - k] and lows[i] < lows[i + k] for k in range(1, n + 1)):
            sl.append(i)
    return sh, sl
```

⚠️ Un swing n'est **confirmé** que `n` bougies après sa formation : ne
jamais l'utiliser avant (biais de look-ahead dans un backtest).

Hiérarchie ICT :
- **STH / STL** (short-term high/low) : swing simple.
- **ITH / ITL** (intermediate-term) : un STH encadré par deux STH plus bas.
- **LTH / LTL** (long-term) : un ITH encadré par deux ITH plus bas.
Cette hiérarchie sert à filtrer le bruit : une cassure d'ITH/ITL pèse plus
qu'une cassure de STH/STL.

## 2. Tendance

- **Haussière** : plus hauts et plus bas ascendants (HH + HL).
- **Baissière** : LH + LL.
- **Range** : ni l'un ni l'autre → on trade les extrémités du range
  (liquidité au-dessus / en dessous), pas le milieu.

## 3. BOS, CHoCH, MSS

| Terme | Définition | Lecture |
|---|---|---|
| **BOS** (Break of Structure) | Clôture au-delà du dernier swing **dans le sens** de la tendance | Continuation |
| **CHoCH** (Change of Character) | Première clôture au-delà du dernier swing **contre** la tendance | Alerte de retournement |
| **MSS** (Market Structure Shift) | CHoCH **accompagné d'un déplacement** (bougies impulsives laissant un FVG), idéalement juste après une prise de liquidité | Retournement validé (entrée ICT) |

Règles objectives :
- Une cassure se valide sur **clôture** (corps), pas sur mèche. Une mèche
  au-delà sans clôture = **prise de liquidité** (voir `ict-liquidity`).
- **Déplacement** = au moins une bougie dont le corps ≥ 1,5 × l'ATR(14) ou
  une série de bougies de même couleur qui laisse au moins un FVG.
- MSS valide = (1) sweep d'un swing opposé, puis (2) clôture au-delà du
  swing qui a précédé le sweep, (3) avec déplacement.

## 4. Structure externe vs interne

- **Externe** : les swings majeurs de l'unité de temps de référence
  (ex. H4/D1). Elle donne le biais.
- **Interne** : les swings à l'intérieur d'une jambe externe (ex. M15).
  Un CHoCH interne dans une tendance externe haussière est souvent un simple
  retracement : **ne pas inverser le biais** tant que la structure externe
  n'est pas cassée.

## 5. Dealing range, premium et discount

Le dealing range est la jambe allant du dernier swing low au dernier swing
high (ou inverse) qui a produit le BOS.

- **Équilibre** = 50 % du range.
- **Premium** = au-dessus de 50 % → zone de vente.
- **Discount** = en dessous de 50 % → zone d'achat.
- **OTE** (Optimal Trade Entry) = retracement 62 %–79 %, point idéal 70,5 %.

```python
def premium_discount(range_low, range_high, price):
    eq = (range_low + range_high) / 2
    pct = (price - range_low) / (range_high - range_low)
    return {"equilibre": eq, "position_pct": pct,
            "zone": "premium" if price > eq else "discount",
            "ote": 0.62 <= (1 - pct) <= 0.79}  # pour un achat dans une jambe haussière
```

## 6. Biais multi-unités de temps (top-down)

1. **Mensuel / hebdo** : où sont les grands niveaux de liquidité et les PD
   arrays HTF ? Vers quoi le prix se dirige-t-il (draw on liquidity) ?
2. **Journalier** : biais du jour (haussier si le prix est en discount d'une
   jambe haussière et vise un plus haut non pris).
3. **H4 / H1** : structure externe, dealing range actuel.
4. **M15 / M5** : MSS et entrée sur PD array.

Règle d'or : **l'unité basse ne contredit pas l'unité haute**. Si D1 est
haussier, on ne cherche que des MSS haussiers en M5/M15.

## 7. Sortie attendue

Quand on demande une analyse de structure, produire :

```
Instrument : EUR_USD — UT de référence H4
Tendance externe : haussière (HH 1.0950 / HL 1.0880)
Dernier événement : BOS haussier le 2026-12-16 08:00 UTC (clôture 1.0955)
Structure interne (M15) : CHoCH baissier → retracement en cours
Dealing range : 1.0880 – 1.0960 ; équilibre 1.0920 ; prix 1.0905 = discount (69 %)
Biais : ACHAT uniquement, invalidé sous 1.0880 (HL externe)
Draw on liquidity : BSL au-dessus de 1.0960 (equal highs)
```

## 8. Pièges

- Confondre mèche et clôture pour valider un BOS.
- Changer de biais sur un CHoCH interne.
- Analyser la structure sur une seule unité de temps.
- Ces notions sont **discrétionnaires** : pour le bot, figer `n`, l'ATR et
  les unités de temps, puis les tester (backtest hors échantillon) avant
  d'y croire.
