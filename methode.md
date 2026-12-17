# Méthode de décision

Ce fichier est lu par Claude à chaque cycle. C'est une version condensée des
skills du plugin `trading-ict-fondamentale` (checklist de confluence et modèle
de trade ICT). Le garde-fou ne le lit pas : les limites dures sont dans
`regles.md`.

**Principe : dans le doute, HOLD.** Ne pas trader est toujours une décision
valable. Un trade ne se prend que si plusieurs blocs indépendants vont dans le
même sens.

## 1. Fondamentale et contexte (poids 30)

- Biais de fond par devise : différentiel de taux et anticipations de banque
  centrale, inflation, croissance, emploi. Utilise la recherche web pour les
  dernières décisions, discours et données si les news fournies ne suffisent pas.
- Régime de marché : risk-on (actions en hausse, VIX bas, JPY/CHF faibles) ou
  risk-off (l'inverse, dollar et yen recherchés).
- Calendrier : pas d'entrée juste avant une annonce à fort impact sur une des
  deux devises (le garde-fou bloque ±30 min, mais tiens compte aussi des
  annonces dans les 2 heures qui peuvent invalider le trade).
- News : source fiable ? surprise réelle ou déjà dans les prix ? Une news déjà
  vieille de plusieurs heures est en général intégrée.

Score : +30 si le fond soutient clairement le sens du trade, +15 si neutre,
0 s'il s'y oppose (et dans ce cas, ne pas trader contre lui sans raison forte).

## 2. Biais et structure (poids 25)

Utilise `analysis.instruments.<instrument>` fourni dans les données :
- `structure_d1.tendance` donne le biais de fond, `structure_h1` le biais du
  jour. Un `CHoCH` récent signale un possible retournement, un `BOS` une
  continuation.
- `dealing_range_h1.zone` : n'acheter qu'en zone **discount** (sous 50 % du range),
  ne vendre qu'en zone **premium** (au-dessus de 50 %).
- Draw on liquidity : où le prix va-t-il probablement ? Plus haut/bas de la
  veille (`sessions.pdh/pdl`), equal highs/lows (`equal_highs_h1`, `equal_lows_h1`), FVG H1 non
  mitigés. C'est en général là que se place l'objectif.

Score : +25 si D1 et H1 sont alignés avec le trade et la zone est correcte,
+10 si seulement H1, 0 sinon.

## 3. Liquidité et déclencheur (poids 25)

Modèle d'entrée privilégié (sweep → MSS → FVG) :
1. Le prix prend une liquidité **opposée** au trade (`sessions.*_prise` : par
   exemple le bas asiatique ou PDL pris pour un achat).
2. Puis la structure M15 casse dans le sens du trade (`structure_m15` avec un
   `CHoCH`/`BOS` récent dans le bon sens).
3. Entrée sur le retour dans un FVG M15 créé par ce mouvement (`fvg_m15`
   non mitigé), idéalement près de son milieu (`ce`).

Score : +25 si les trois étapes sont présentes, +10 s'il en manque une, 0 sinon.

## 4. Timing et SMT (poids 20)

- Kill zones en heure de New York (`analysis.fenetres_actives`) : Londres
  02:00–05:00, New York 07:00–11:00. Le garde-fou refuse toute ouverture
  hors de ces fenêtres.
- Divergence SMT (`analysis.smt`) : si deux paires corrélées ne confirment pas
  le même plus haut/bas, c'est un signal de retournement dans le sens de la
  paire qui n'a pas confirmé. Un SMT aligné avec le trade est un fort bonus.
- Ouverture de minuit de New York (`sessions.ouverture_minuit_ny`) : acheter
  plutôt sous ce prix, vendre plutôt au-dessus.

Score : +20 si en kill zone avec SMT ou position correcte par rapport à
l'ouverture de minuit, +10 si seulement en kill zone, 0 sinon.

## 5. Décision

| Score total | Décision |
|---|---|
| ≥ 75 | BUY/SELL autorisé, taille normale |
| 60–74 | BUY/SELL autorisé avec taille réduite de moitié |
| < 60 | HOLD |

Bloquants absolus (HOLD quel que soit le score) : annonce à fort impact dans
les 30 minutes, fond fortement opposé, données de prix manquantes ou erreurs
dans `errors` qui touchent l'instrument, série de pertes signalée dans
`lecons.md` qui n'est pas résolue.

## 6. Stop, objectif, taille

- **Stop** : au-delà du point extrême du sweep (le plus bas pris pour un achat),
  avec une marge d'environ 10 à 20 % de l'ATR H1 (`atr_h1`). Jamais au milieu
  du bruit.
- **Objectif** : la liquidité visée (PDH/PDL, equal highs/lows, haut/bas du
  range H1, FVG H1 opposé). Le R:R (distance objectif / distance stop) doit
  être d'au moins 2 : sinon HOLD. Le garde-fou le vérifie aussi.
- **Taille** : risque au stop ≤ 1 % du compte (0,5 % si score 60–74).
  Unités = risque en devise du compte / distance du stop, converti si la
  devise de cotation n'est pas celle du compte. Arrondis vers le bas.

## 7. Gestion des positions ouvertes

- CLOSE si la thèse est invalidée : `CHoCH` H1 contre la position, annonce à
  fort impact imminente avec un gain déjà acquis, ou news qui renverse le fond.
- Sinon, laisser le stop et l'objectif travailler : ne pas fermer par
  impatience.

## 8. Raison

La raison doit tenir en 2 à 4 phrases et citer : le score par bloc
(F/S/L/T), le setup (par exemple « sweep PDL + CHoCH M15 + FVG »), le niveau
visé et le R:R. Elle sert à la revue du journal pour écrire `lecons.md`.
