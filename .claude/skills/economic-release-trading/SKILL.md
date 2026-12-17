---
name: economic-release-trading
description: Trading autour des publications économiques — hiérarchie des indicateurs par impact (NFP, CPI, PCE, FOMC, PIB, PMI/ISM, ventes au détail, chômage, salaires), consensus vs réel, calcul de la surprise standardisée, révisions, réactions types et durée, comportement des spreads, règles de blackout, stratégies avant / pendant / après et utilisation du calendrier du bot. À utiliser avant une journée chargée en news ou pour expliquer un mouvement violent.
---

# Publications économiques

## 1. Hiérarchie par impact (devises majeures)

| Niveau | US | Zone euro | UK | Japon | Autres |
|---|---|---|---|---|---|
| **Très fort** | FOMC, NFP (emploi non agricole + chômage + salaires), CPI | Décision BCE, HICP flash | Décision BoE, CPI | Décision BoJ | Décisions RBA, BoC, RBNZ, BNS ; emploi Canada et Australie |
| **Fort** | PCE core, PIB, ISM manufacturier et services, ventes au détail, JOLTS | PMI flash, PIB, IFO, ZEW | Emploi et salaires, PIB, PMI | Tokyo CPI, Tankan | CPI Australie, Canada |
| **Moyen** | Inscriptions au chômage (jeudi), PPI, confiance (UMich, Conference Board), commandes de biens durables | Ventes au détail, chômage | Ventes au détail | — | Balance commerciale Chine, PMI Chine |
| Faible | Le reste | | | | |

Dans le bot, l'impact vient du champ `impact` du calendrier
(High / Medium / Low). Le garde-fou bloque les ouvertures ±30 min autour
des événements « High » de la devise concernée.

## 2. La surprise, seule chose qui compte

```
surprise_brute     = réel − consensus
surprise_standard  = (réel − consensus) / écart-type historique des surprises de cet indicateur
```
Une surprise de ±1 écart-type est notable, ±2 est majeure. Sans
historique, comparer à l'écart habituel entre consensus et réel (ex. CPI
mensuel US : 0,1 point est déjà une surprise).

Points d'attention :
- **Révisions** : un NFP au-dessus du consensus avec une forte révision à
  la baisse du mois précédent peut être lu comme décevant.
- **Composantes** : pour le CPI, le **core** (hors énergie et
  alimentation) et le « supercore » (services hors logement) pèsent plus
  que le chiffre global ; pour le NFP, les salaires horaires et le
  chômage comptent autant que les créations d'emplois.
- **Contexte** : une donnée d'emploi forte est haussière pour l'USD quand
  le marché craint l'inflation, mais peut être neutre quand la Fed a déjà
  fixé sa trajectoire.

## 3. Réactions types (à vérifier dans le journal)

| Donnée US > consensus | USD | Rendements 2 ans | Actions | Or |
|---|---|---|---|---|
| CPI / PCE | ↑ | ↑ | ↓ | ↓ |
| NFP / salaires | ↑ | ↑ | ↓ ou ↑ selon régime | ↓ |
| ISM / ventes au détail | ↑ | ↑ | ↑ (croissance) | ↓ |
| Chômage plus haut | ↓ | ↓ | ↑ ou ↓ | ↑ |

## 4. Dynamique d'une publication

1. **Avant** (−30 à 0 min) : liquidité qui s'évapore, spreads qui
   s'élargissent, parfois un mouvement de positionnement.
2. **0 à 2 min** : choc algorithmique, glissements importants, mèches
   dans les deux sens.
3. **2 à 15 min** : premier vrai mouvement ; souvent un retracement de la
   mèche initiale (zone ICT : FVG laissé par le choc).
4. **15 min à fin de session** : la tendance post-news s'installe si la
   surprise est réelle et cohérente avec les rendements.

## 5. Stratégies

- **Ne pas trader** la publication elle-même (règle par défaut du bot).
- **Après** (≥ 15–30 min) : si la surprise est forte et que les rendements
  confirment, chercher un setup ICT dans le sens de la surprise (sweep de
  la mèche de news + MSS + FVG).
- **Fading** : si le mouvement initial contredit la surprise (ex. bon
  chiffre mais USD baisse), le marché lit autre chose (révisions,
  composantes) : suivre le marché, pas le chiffre.
- Positions ouvertes avant une donnée très forte : réduire ou fermer
  (`CLOSE`), ou accepter le risque de glissement au-delà du stop.

## 6. Préparation quotidienne (format pour la raison du bot)

```
Calendrier 2026-12-17 (UTC)
13:30 USD CPI m/m (cons. 0,3 %, préc. 0,2 %) — High — blackout 13:00–14:00 sur toutes les paires USD
13:30 USD CPI core m/m (cons. 0,3 %) — High
15:00 USD Discours d'un membre du FOMC (colombe) — Medium
Plan : pas d'ouverture avant 14:00 ; si CPI core ≥ 0,4 % (surprise +1σ) et 2 ans US ↑ → biais USD haussier pour la séance NY
```

## 7. Sources gratuites

- Calendrier : flux ForexFactory (utilisé par le bot), calendriers publics
  des sites d'information financière.
- Données officielles : BLS (CPI, NFP), BEA (PIB, PCE), Census (ventes au
  détail), Eurostat, ONS, etc., qui publient les communiqués et des flux
  RSS.
- Historique des séries : FRED (clé API gratuite).
Voir `market-data-free-sources`.

## 8. Pièges

- Comparer au chiffre précédent au lieu du consensus.
- Oublier les révisions et les composantes.
- Croire qu'un stop protège pendant une news : le glissement peut être
  important.
- Utiliser un calendrier dans le mauvais fuseau horaire (le bot convertit
  tout en UTC).
