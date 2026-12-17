---
name: ict-pd-arrays
description: Identification objective des PD arrays (premium/discount arrays) ICT — fair value gap (FVG / imbalance), inversion FVG (IFVG), balanced price range (BPR), volume imbalance, liquidity void, order block (OB), breaker block, mitigation block, rejection block, propulsion block, consequent encroachment (CE), OTE. À utiliser pour trouver les zones d'entrée, de stop et de cible ICT et pour les coder dans le bot.
---

# PD arrays ICT

Un PD array est une zone de prix où le marché est susceptible de réagir.
On ne l'utilise **que** :
1. dans le sens du biais (voir `ict-market-structure`),
2. en **discount** pour acheter, en **premium** pour vendre,
3. de préférence **après** une prise de liquidité (voir `ict-liquidity`),
4. pendant une **kill zone** (voir `ict-time-sessions`).

## Hiérarchie ICT (du premium vers le discount, pour un achat)

Ordre de « force » le plus souvent cité, à utiliser comme règle de
préférence quand plusieurs zones se chevauchent :
`Mitigation / Breaker > Order Block > FVG > Liquidity Void > Rejection Block`
Plus important que l'ordre : **la confluence** (plusieurs PD arrays au même
niveau, + OTE, + niveau HTF).

## 1. Fair Value Gap (FVG)

Motif à 3 bougies où les mèches des bougies 1 et 3 ne se recouvrent pas.

- **FVG haussier (BISI)** : `low[3] > high[1]` → zone `[high[1], low[3]]`.
- **FVG baissier (SIBI)** : `high[3] < low[1]` → zone `[high[3], low[1]]`.
- **CE (consequent encroachment)** = milieu du FVG : niveau de réaction clé.
- Un FVG est **mitigé** quand le prix y revient ; **invalidé** quand une
  bougie clôture au-delà du bord opposé.

```python
def fvgs(c, min_size=0.0):
    out = []
    for i in range(2, len(c)):
        a, b, d = c[i - 2], c[i - 1], c[i]
        if d.low > a.high and d.low - a.high >= min_size:
            out.append({"type": "bull", "i": i - 1, "bas": a.high, "haut": d.low, "ce": (a.high + d.low) / 2})
        if d.high < a.low and a.low - d.high >= min_size:
            out.append({"type": "bear", "i": i - 1, "bas": d.high, "haut": a.low, "ce": (d.high + a.low) / 2})
    return out
```

Filtre recommandé : `min_size ≥ 0,1 × ATR(14)` pour ignorer les micro-gaps,
et bougie centrale à fort corps (déplacement).

### Variantes
- **IFVG (inversion FVG)** : FVG invalidé par une clôture au-delà ; il
  change de rôle (un FVG haussier cassé devient résistance).
- **BPR (balanced price range)** : chevauchement d'un FVG haussier et d'un
  FVG baissier consécutifs ; zone très réactive.
- **Volume imbalance** : écart entre les **corps** de deux bougies
  consécutives alors que leurs mèches se chevauchent.
- **Liquidity void** : grande jambe impulsive à sens unique, faite de
  plusieurs FVG ; le prix tend à revenir la « rééquilibrer ».

## 2. Order Block (OB)

- **OB haussier** : la **dernière bougie baissière** avant un déplacement
  haussier qui casse la structure (BOS / MSS).
- **OB baissier** : la dernière bougie haussière avant un déplacement
  baissier qui casse la structure.
- Zone : de l'ouverture au plus bas de la bougie (OB haussier), avec
  **mean threshold** = 50 % du corps. Variante stricte : le corps seulement.
- **Validité** : (1) le déplacement laisse un FVG, (2) il casse un swing,
  (3) l'OB n'a pas encore été revisité. Une clôture sous le mean threshold
  (pour un OB haussier) l'affaiblit ; une clôture sous son plus bas
  l'invalide.

```python
def bullish_ob(c, bos_index):
    """Dernière bougie baissière avant le déplacement qui a produit le BOS."""
    for j in range(bos_index - 1, -1, -1):
        if c[j].close < c[j].open:
            return {"haut": c[j].open, "bas": c[j].low, "mt": (c[j].open + c[j].close) / 2, "i": j}
    return None
```

## 3. Breaker block

Un OB qui a **échoué** : après une prise de liquidité, le prix casse la
structure dans l'autre sens et traverse l'OB.
- **Breaker haussier** : séquence plus bas → plus haut → plus bas plus bas
  (sweep de SSL) → cassure haussière du plus haut. La dernière bougie
  haussière avant le plus bas plus bas devient support au retour.
- Plus fiable qu'un OB car il intègre une prise de liquidité.

## 4. Mitigation block

Comme un breaker, mais **sans** nouveau plus bas (pas de sweep) : le
retournement se fait sur un plus bas plus haut. Plus faible qu'un breaker.

## 5. Rejection block

Longues mèches à un extrême : la zone entre le corps et l'extrémité des
mèches. On entre au retour dans le corps, stop au-delà des mèches.

## 6. Propulsion block

Petite bougie qui se forme **sur** un OB et propulse le prix : se comporte
comme un OB plus serré ; utile pour un stop plus court.

## 7. OTE (Optimal Trade Entry)

Retracement de Fibonacci de la jambe de déplacement : zone 62 %–79 %, point
idéal 70,5 %. Cibles : extensions −0,27, −0,62, −1 (et −2 pour une cible
étendue). La meilleure entrée = OTE **qui contient** un FVG ou un OB.

## 8. Placement du stop et de la cible

| Élément | Achat | Vente |
|---|---|---|
| Entrée | Bord du FVG, CE, ou mean threshold de l'OB | Idem côté premium |
| Stop | Sous le plus bas du sweep / de l'OB + marge (spread + 0,1–0,2 ATR) | Au-dessus |
| Cible 1 | Pool de liquidité opposé le plus proche (PDH, EQH) | (PDL, EQL) |
| Cible 2 | FVG HTF non comblé, PWH, extension −1 | Idem |

Exiger un **R:R ≥ 2** sur la cible 1, sinon passer. Vérifier que la taille
calculée respecte `risque_max_par_trade_pct` de `regles.md`.

## 9. Sortie attendue

```
PD arrays EUR_USD (M15, biais haussier, prix 1.0906 en discount)
1. FVG haussier 1.0898–1.0904 (CE 1.0901), formé 07:30 UTC, non mitigé  ← confluence OTE 70 %
2. OB haussier 1.0889–1.0896 (MT 1.0893), à l'origine du MSS de 07:30
3. IFVG baissier invalidé à 07:45 → support 1.0910
Plan : achat limite 1.0901 (CE), stop 1.0884 (sous sweep 1.0889 − marge), cible 1 EQH 1.0961 → R:R 3,5
```

## 10. Pièges

- Marquer **tous** les FVG : seuls ceux créés par un déplacement qui casse
  la structure comptent.
- Utiliser un OB déjà revisité plusieurs fois.
- Acheter un PD array haussier situé en **premium** : c'est contraire à la
  méthode.
- Ignorer l'unité de temps : un FVG H4 pèse beaucoup plus qu'un FVG M1.
