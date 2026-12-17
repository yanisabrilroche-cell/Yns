---
name: orderflow-analysis
description: Analyse de l'orderflow — footprint, delta, cumulative volume delta (CVD), absorption, épuisement (exhaustion), déséquilibres et stacked imbalances, enchères inachevées, volume profile (POC, value area, HVN/LVN), VWAP et bandes, carnet d'ordres (DOM), icebergs, spoofing, tape reading. Comprend la limite du forex spot (pas de volume centralisé : tick volume ou futures CME 6E/6B/6J) et des formules codables. À utiliser pour confirmer une entrée, lire la réaction sur un niveau ou comprendre qui contrôle le marché.
---

# Orderflow

L'orderflow lit **qui agit** : les acheteurs et vendeurs **agressifs**
(ordres au marché, qui prennent la liquidité) contre les ordres **passifs**
(limites, qui fournissent la liquidité). Le prix monte quand l'agression
acheteuse consomme les offres plus vite qu'elles ne sont remplacées.

## 0. Limite capitale pour ce projet : le forex spot

Le forex spot est décentralisé : **il n'existe pas de volume ni de carnet
d'ordres global**. Le volume d'un courtier (dont OANDA) est un **tick
volume** (nombre de changements de prix), corrélé au volume réel mais sans
direction acheteur/vendeur.

Options, de la meilleure à la plus faible :
1. **Futures CME** sur devises (volume et carnet centralisés) :
   6E (EUR), 6B (GBP), 6J (JPY, coté à l'envers d'USD/JPY), 6A, 6C, 6S ;
   et ES/NQ pour les indices, GC pour l'or, CL pour le pétrole.
   Données temps réel en général payantes (flux CME via la plateforme).
2. **Tick volume** du courtier : utilisable pour le volume profile et les
   pics de volume, **pas** pour le delta.
3. **Delta approché** par la règle du tick (tick montant = achat, tick
   descendant = vente) : approximation grossière, à valider.

Le bot actuel ne récupère que des bougies OHLC : pour un vrai orderflow,
ajouter une source de données de futures (et un adaptateur dans
`tradingbot/data.py`).

## 1. Delta et CVD

- **Delta d'une bougie** = volume acheteur agressif − volume vendeur agressif.
- **CVD** = somme cumulée des deltas depuis un point d'ancrage (début de
  session).

```python
def tick_rule_delta(prices, volumes):
    """Approximation : tick montant = achat, descendant = vente, inchangé = même sens que le précédent."""
    delta, side = 0.0, 0
    for i in range(1, len(prices)):
        if prices[i] > prices[i - 1]:
            side = 1
        elif prices[i] < prices[i - 1]:
            side = -1
        delta += side * volumes[i]
    return delta
```

Lectures :
| Prix | CVD | Lecture |
|---|---|---|
| Plus haut plus haut | Plus haut plus haut | Tendance saine |
| Plus haut plus haut | Plus haut **plus bas** | Divergence : les acheteurs s'essoufflent |
| Plus bas plus bas | Plus bas **plus haut** | Vendeurs absorbés : retournement possible |
| Stagne | Très négatif | **Absorption** acheteuse (limites passives absorbent les ventes) |

## 2. Footprint (bougies à grappes)

Chaque bougie montre, prix par prix, le volume au bid (ventes agressives)
et à l'ask (achats agressifs).

- **Déséquilibre (imbalance)** : volume à l'ask d'un niveau ≥ 300 % du
  volume au bid du niveau **juste en dessous** (comparaison en diagonale),
  et inversement pour un déséquilibre vendeur.
- **Stacked imbalances** : ≥ 3 déséquilibres consécutifs dans le même
  sens → zone de soutien/résistance (souvent à l'origine d'un FVG ICT).
- **Enchère inachevée (unfinished auction)** : volume non nul des deux
  côtés à l'extrême de la bougie → le prix y reviendra probablement.
- **Enchère finie** : volume nul d'un côté à l'extrême → extrême plus
  fiable.

```python
def diagonal_imbalances(levels, ratio=3.0):
    """levels: liste triée du plus bas au plus haut de (prix, bid_vol, ask_vol)."""
    out = []
    for i in range(1, len(levels)):
        p, _, ask = levels[i]
        _, bid_below, _ = levels[i - 1]
        if bid_below > 0 and ask / bid_below >= ratio:
            out.append(("achat", p))
        p_low, bid, _ = levels[i - 1]
        _, _, ask_above = levels[i]
        if ask_above > 0 and bid / ask_above >= ratio:
            out.append(("vente", p_low))
    return out
```

## 3. Absorption et épuisement

- **Absorption** : gros volume agressif dans un sens **sans** progression
  du prix → des ordres passifs importants absorbent. À un sweep ICT de SSL,
  une absorption acheteuse (gros delta négatif, le prix ne descend plus)
  confirme le retournement.
- **Épuisement (exhaustion)** : volume qui **diminue** à mesure que le prix
  avance vers l'extrême → plus de combustible.
- **Initiative** : gros delta dans le sens du mouvement avec expansion du
  range → mouvement sain (le « déplacement » ICT vu en volume).

## 4. Volume profile

- **POC** (point of control) : prix au volume maximal de la période.
- **Value area** (VA) : zone qui contient 70 % du volume ; **VAH** / **VAL**
  ses bornes.
- **HVN** (high volume node) : zone d'acceptation, le prix y ralentit.
- **LVN** (low volume node) : zone de rejet, le prix la traverse vite
  (équivalent volume d'un liquidity void / FVG).
- **Naked POC** : POC d'une session passée jamais revisité → aimant.

Règles classiques :
- Ouverture **dans** la VA de la veille → journée de range probable.
- Ouverture **hors** de la VA et acceptation (2 périodes de 30 min) →
  mouvement vers le POC / l'autre bord (« règle des 80 % » si le prix
  revient dans la VA et y reste).

```python
def volume_profile(prices, volumes, bins=50, va=0.70):
    import numpy as np
    hist, edges = np.histogram(prices, bins=bins, weights=volumes)
    poc = int(hist.argmax())
    lo = hi = poc
    total, acc = hist.sum(), hist[poc]
    while acc < va * total:
        up = hist[hi + 1] if hi + 1 < len(hist) else -1
        dn = hist[lo - 1] if lo > 0 else -1
        if up >= dn:
            hi += 1; acc += up
        else:
            lo -= 1; acc += dn
    centre = (edges[:-1] + edges[1:]) / 2
    return {"poc": centre[poc], "val": edges[lo], "vah": edges[hi + 1]}
```

## 5. VWAP

VWAP = Σ(prix typique × volume) / Σ(volume) depuis l'ancrage (session ou
événement). Bandes à ±1 et ±2 écarts-types pondérés.
- Au-dessus du VWAP : les acheteurs de la session sont gagnants (biais
  haussier intraday).
- Retour au VWAP en tendance = zone d'entrée ; rejet à +2σ = excès.
- **VWAP ancré** sur un événement (sweep, news) : très utile avec ICT.

## 6. Carnet d'ordres (DOM) et tape

- **Murs** (gros ordres limites) : peuvent être réels (soutien) ou du
  **spoofing** (retirés avant d'être touchés) → ne jamais s'y fier seuls.
- **Iceberg** : un niveau qui se recharge sans cesse alors qu'il est exécuté
  → gros intervenant passif.
- **Tape** : accélération des transactions et grosses tailles au marché =
  initiative.
- Disponible uniquement sur marché centralisé (futures, actions).

## 7. Confluence avec ICT

| ICT | Confirmation orderflow |
|---|---|
| Sweep de SSL | Absorption acheteuse, delta négatif qui ne fait plus baisser le prix, divergence CVD |
| MSS avec déplacement | Delta positif fort, stacked imbalances acheteuses |
| FVG | LVN sur le profil ; stacked imbalances à l'origine |
| Retour dans le FVG | Delta qui se retourne en positif dans la zone |
| Cible (BSL) | Épuisement à l'approche, absorption vendeuse |

## 8. Sortie attendue

```
Orderflow EUR (futures 6E, M5, session Londres)
Sweep du PDL 07:15 UTC : delta −2 300 contrats sur la bougie, mais clôture dans le haut de la bougie → absorption acheteuse
CVD : plus bas plus haut alors que le prix fait un plus bas plus bas → divergence haussière
07:30 : 3 stacked imbalances acheteuses 1.0898–1.0901 (= FVG ICT)
Profil de la veille : POC 1.0928 (cible intermédiaire), VAL 1.0902
Conclusion : orderflow confirme le scénario d'achat ICT
```

## 9. Pièges

- Lire un « delta » sur du tick volume forex : il n'existe pas.
- Confondre futures et spot (6J est l'inverse d'USD/JPY ; base et
  horaires de roll différents).
- Sur-interpréter un seul gros ordre dans le carnet (spoofing).
- Ignorer le roll des futures (changement de contrat trimestriel) dans les
  séries historiques.
