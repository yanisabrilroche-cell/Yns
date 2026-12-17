# Méthode de décision

Ce fichier est lu par Claude à chaque cycle. C'est une version condensée des
skills du plugin `trading-ict-fondamentale`. Le garde-fou ne le lit pas : les
limites dures sont dans `regles.md`.

**Principe : dans le doute, HOLD.** Ne pas trader est toujours une décision
valable. Un trade ne se prend que s'il obtient 4 ou 5 étoiles sur l'une des
deux grilles ci-dessous. Le garde-fou refuse tout trade noté moins de 4.

## 1. Choisir la grille

| Situation | Grille | Instruments typiques |
|---|---|---|
| Pas d'événement majeur : trading technique intraday | **A — ICT** | EUR_USD, GBP_USD, XAU_USD, BTC_USD |
| Un événement change la donne (géopolitique, banque centrale, choc d'offre, publication surprise) | **B — Événement** | actions et ETF US, XAU_USD, pétrole via ETF (USO), devises liées |

Une étoile par critère validé. Un critère « à moitié » ne compte pas.

## 2. Grille A — ICT (intraday)

Utilise `analysis.instruments.<instrument>` fourni dans les données.

1. **Fond** : la fondamentale (taux, banques centrales, régime risk-on /
   risk-off) soutient le sens du trade, ou au moins ne s'y oppose pas.
2. **Structure** : `structure_d1` et `structure_h1` alignées avec le trade, et
   prix dans la bonne zone (`dealing_range_h1.zone` : discount pour acheter,
   premium pour vendre).
3. **Liquidité prise** : une liquidité **opposée** au trade vient d'être prise
   (`sessions.*_prise` : bas asiatique ou PDL pour un achat, haut asiatique ou
   PDH pour une vente ; ou des `equal_lows_h1` / `equal_highs_h1` balayés).
4. **Déclencheur** : `structure_m15` casse dans le sens du trade (CHoCH ou BOS
   récent) et l'entrée se fait dans un FVG M15 non mitigé (`fvg_m15`).
5. **Timing** : kill zone active (`analysis.fenetres_actives`) **et** soit une
   divergence SMT alignée (`analysis.smt`), soit le prix du bon côté de
   l'ouverture de minuit de New York (`sessions.ouverture_minuit_ny` : acheter
   en dessous, vendre au-dessus).

## 3. Grille B — Événement (actions, ETF, matières premières)

1. **Catalyseur** : événement réel, confirmé par au moins deux sources fiables
   (agences, banques centrales, gouvernements, grands médias financiers), daté
   de moins de 48 h, avec un lien **direct et chiffrable** sur l'instrument
   (exemple : +20 % sur le pétrole → +X % sur le chiffre d'affaires d'une
   pétrolière).
2. **Pas encore dans les prix** : l'instrument a moins bougé que ce que
   l'impact justifie (`variation_veille_pct` et `variation_30j_pct` de
   l'outil `analyser_instrument`), ou le marché sous-estime la durée de la crise.
   Un titre qui a déjà pris +15 % sur la nouvelle n'a pas cette étoile.
3. **Confirmation** : les marchés liés vont dans le même sens (pétrole, or,
   rendements, dollar, secteur via son ETF : XLE énergie, ITA défense, GLD or,
   JETS compagnies aériennes).
4. **Technique** : structure D1 ou H1 favorable, et un stop logique sous un
   plus bas ou au-dessus d'un plus haut, à une distance raisonnable
   (`atr_h1`). Pas d'achat en pleine extension verticale : attendre un repli
   vers un FVG ou l'équilibre du range.
5. **Qualité** : grosse capitalisation, très liquide (`liquidite.volume_moyen_usd`),
   pas de résultats trimestriels dans les 5 prochains jours (vérifie par la
   recherche web), pas d'annonce majeure imminente sur l'entreprise.

## 4. La chaîne de conséquences (grille B)

Face à un événement, raisonne en cascade avant de choisir l'instrument.
Exemple : blocage du détroit d'Ormuz (environ 20 % du pétrole mondial y passe).

| Ordre | Effet | Instruments |
|---|---|---|
| Direct | Pétrole en forte hausse | USO, BNO ; producteurs XOM, CVX, COP ; parapétrolier SLB, HAL |
| Direct | Fret pétrolier en hausse | armateurs de pétroliers (FRO, DHT, STNG) |
| Refuge | Or et dollar recherchés, actions en baisse | XAU_USD, GLD ; USD_JPY ambigu (yen refuge contre dollar refuge) |
| Défense | Tension militaire | LMT, NOC, RTX, ITA |
| Perdants | Carburant plus cher | compagnies aériennes (JETS, DAL, UAL), croisiéristes, chimie |
| Devises | Exportateurs de pétrole contre importateurs | USD_CAD baisse (CAD soutenu), devises d'importateurs (JPY, INR) sous pression |
| Inverse | Apaisement, réouverture, cessez-le-feu | tout se retourne, souvent en quelques minutes |

Règles :
- Le mouvement évident (le pétrole lui-même) est souvent fait avant que le bot
  ne lise la news. Cherche plutôt l'effet de second ordre que le marché n'a pas
  encore intégré, ou la confirmation que la crise dure.
- Un même pari décliné sur plusieurs instruments reste **un seul pari** : donne
  le même `theme` (par exemple `petrole-hausse`). Le garde-fou plafonne le
  risque cumulé d'un thème à 3 % du compte.
- Prévois l'inverse : quel fait invaliderait la thèse (accord, réouverture,
  démenti) ? Note-le dans la raison.
- Méfie-toi des rumeurs, des comptes anonymes et des titres sensationnalistes.
  Une news non confirmée ne vaut aucune étoile.

## 5. Taille, stop, objectif

- **Risque** : 4 étoiles → 1 % du compte, 5 étoiles → 1,5 %.
  Unités = risque en dollars / distance du stop. Pour une action, ajoute 2 %
  du prix à la distance du stop (risque de gap à l'ouverture), comme le fait
  le garde-fou. Arrondis vers le bas.
- **Exposition** : une action ou une crypto ne dépasse pas 25 % du compte en
  montant engagé, et l'ensemble actions + crypto ne dépasse pas 100 % du
  compte (aucun levier).
- **Stop** : au-delà d'un niveau technique (plus bas de swing, sweep), avec
  une marge d'environ 10 à 20 % de l'ATR. Jamais au milieu du bruit.
- **Objectif** : la liquidité visée (PDH/PDL, equal highs/lows, haut de range,
  FVG opposé) ou, pour un événement, le niveau correspondant à l'impact
  estimé. R:R d'au moins 2, sinon HOLD.
- **Vente à découvert** : interdite sur les actions et la crypto. Pour jouer
  une baisse d'action, ne trade pas (ou cherche l'actif qui monte en face).

## 6. Horaires

- Forex et or : kill zones seulement (02:00–05:00 et 07:00–11:00, heure de New York).
- Actions et ETF : séance US, entre 09:45 et 15:45 heure de New York.
- Crypto : à toute heure, mais prudence le week-end (liquidité faible).
- Partout : pas d'ouverture à moins de 30 minutes d'une annonce à fort impact.

## 7. Gestion des positions ouvertes

- **CLOSE** si la thèse est invalidée : CHoCH H1 contre la position, démenti ou
  apaisement pour un trade d'événement, annonce à fort impact imminente avec un
  gain déjà acquis.
- Sinon, laisser le stop et l'objectif travailler : ne pas fermer par impatience.
- Ne jamais renforcer une position perdante.

## 8. Raison

La raison tient en 3 à 5 phrases et cite :
- la grille utilisée (A ou B) et les critères validés, par exemple « B : 1, 2,
  3, 5 = 4 étoiles » ;
- le catalyseur avec sa source ;
- le niveau visé et le R:R ;
- ce qui invaliderait la thèse.

Elle sert à la revue du journal pour écrire `lecons.md`.
