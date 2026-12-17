---
name: smt-divergence
description: SMT divergence (Smart Money Technique / « crack in correlation ») — comparer des actifs corrélés (EUR/USD vs GBP/USD vs DXY, ES vs NQ vs YM, or vs argent, USD/CHF vs EUR/USD inverse) pour repérer un plus haut ou un plus bas qu'un seul actif confirme. Définitions codables, choix des paires, unités de temps, validation, confluence avec la liquidité ICT et pièges. À utiliser pour confirmer un retournement après une prise de liquidité.
---

# SMT divergence

Principe : deux actifs normalement très corrélés devraient faire leurs
plus hauts / plus bas **ensemble**. Quand l'un fait un nouveau plus bas et
l'autre **non**, la corrélation « craque » : le mouvement de l'actif le plus
faible n'est pas confirmé et un retournement devient plus probable —
surtout si ce nouveau plus bas a pris de la liquidité (voir `ict-liquidity`).

## 1. Paires utilisables

| Groupe | Corrélation | Remarque |
|---|---|---|
| EUR/USD – GBP/USD | Positive | Le classique forex |
| EUR/USD – DXY | **Inverse** | Comparer un plus bas d'EUR/USD à un plus haut du DXY |
| GBP/USD – DXY | Inverse | |
| EUR/USD – USD/CHF | Inverse | |
| AUD/USD – NZD/USD | Positive | |
| USD/JPY – US10Y (rendement) | Positive (souvent) | Plus instable |
| ES (S&P 500) – NQ (Nasdaq) – YM (Dow) | Positive | Le classique indices |
| Or – Argent | Positive | |
| BTC – ETH | Positive | |

Vérifier la corrélation **récente** avant d'utiliser une paire : exiger
une corrélation des rendements ≥ 0,7 (ou ≤ −0,7 pour les inverses) sur les
100 dernières bougies de l'unité de temps utilisée.

```python
import numpy as np
def rolling_corr(close_a, close_b, n=100):
    ra, rb = np.diff(np.log(close_a[-n-1:])), np.diff(np.log(close_b[-n-1:]))
    return float(np.corrcoef(ra, rb)[0, 1])
```

## 2. Définition objective

Sur la même fenêtre temporelle (mêmes horodatages, même unité de temps),
comparer deux swings du même type (voir `ict-market-structure` pour les
swings) :

- **SMT haussière** (après une baisse) : l'actif A fait un **plus bas plus
  bas** que son swing low de référence, l'actif B fait un **plus bas plus
  haut** (il ne prend pas son swing low). Pour une paire inverse (ex.
  EUR/USD vs DXY), remplacer « plus bas de B » par « plus haut de B ».
- **SMT baissière** : A fait un plus haut plus haut, B un plus haut plus bas.

```python
def smt(ref_a, new_a, ref_b, new_b, kind, inverse=False):
    """ref/new = prix du swing de référence et du nouveau swing.
    kind='bull' compare des plus bas ; 'bear' des plus hauts."""
    if inverse:  # B évolue à l'envers : un plus bas de A ↔ un plus haut de B
        ref_b, new_b = -ref_b, -new_b
    if kind == "bull":
        a_ll, b_ll = new_a < ref_a, new_b < ref_b
        return a_ll != b_ll  # un seul des deux prend le plus bas
    a_hh, b_hh = new_a > ref_a, new_b > ref_b
    return a_hh != b_hh
```

L'actif qui **n'a pas** fait l'extrême est le plus fort (pour une SMT
haussière) : c'est souvent lui qu'on achète, ou on achète l'autre au
retour dans son FVG.

## 3. Swings de référence pertinents

Une SMT a de la valeur **seulement à un niveau de liquidité** :
- PDH / PDL, Asian high / low, London high / low,
- EQH / EQL,
- plus haut / bas de la semaine précédente,
- extrêmes d'un dealing range HTF.

Une SMT au milieu de nulle part est du bruit.

## 4. Unités de temps

- SMT HTF (H4, D1) : retournement de swing de plusieurs jours.
- SMT intraday (M5, M15) dans une kill zone : déclencheur du modèle 2022 /
  Silver Bullet.
- Toujours **aligner** : une SMT M5 haussière contre un biais D1 baissier
  ne vaut qu'un retracement.

## 5. Procédure

1. Biais et DOL (voir `ict-trade-model`).
2. Le prix arrive sur un pool de liquidité en kill zone.
3. Comparer le comportement des actifs corrélés sur ce pool.
4. SMT détectée → attendre le MSS + FVG sur l'actif choisi.
5. Entrée, stop au-delà de l'extrême du sweep, cible à la liquidité
   opposée.

## 6. Sortie attendue

```
SMT haussière EUR_USD / GBP_USD — M15, Londres, 2026-12-17
Référence : PDL (EUR 1.0895 | GBP 1.2690)
07:15 UTC : EUR_USD 1.0889 (plus bas plus bas, PDL pris) | GBP_USD 1.2702 (PDL non pris)
Corrélation 100 bougies M15 : 0,86 ✔
Lecture : SSL d'EUR prise sans confirmation de GBP → force relative de GBP, retournement probable
Confirmation attendue : MSS haussier M5/M15 sur EUR_USD avec FVG
```

## 7. Données dans le bot

Le bot collecte déjà les bougies H1 de chaque instrument de `INSTRUMENTS`
(alignées par horodatage) : ajouter les instruments corrélés (ex.
`GBP_USD`) à la liste suffit pour que Claude les compare. Le DXY n'est pas
un instrument forex de courtier : l'approcher par un panier (EUR/USD
inversé pèse 57,6 % du DXY) ou par un CFD si le courtier en propose.

## 8. Pièges

- Comparer des bougies non alignées (fuseaux, horaires de clôture).
- Oublier qu'une paire est inverse.
- Utiliser une SMT pendant une news qui ne concerne qu'une devise (ex.
  données UK → GBP diverge pour une raison fondamentale, pas « smart
  money »).
- La SMT est une **confluence**, pas un signal autonome.
