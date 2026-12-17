---
name: central-bank-analysis
description: Analyse des banques centrales — calendrier des réunions (Fed/FOMC, BCE, BoE, BoJ, BNS, RBA, RBNZ, BoC), lecture des communiqués et changements de mots, conférences de presse, procès-verbaux (minutes), projections (dot plot), discours des membres (faucons / colombes), forward guidance, bilan (QE/QT), interventions de change, et scoring hawkish/dovish par rapport aux attentes. À utiliser avant, pendant et après une décision de taux ou un discours de banquier central.
---

# Banques centrales

Le marché ne réagit pas à la décision mais à **l'écart avec ce qui était
attendu**. Une hausse de taux entièrement anticipée peut faire baisser la
devise si le discours laisse entendre que c'est la dernière.

## 1. Les acteurs

| Banque | Devise | Réunions / an | Particularités |
|---|---|---|---|
| Fed (FOMC) | USD | 8 | Décision 14:00 NY, conférence 14:30 NY ; dot plot en mars, juin, septembre, décembre ; minutes 3 semaines après |
| BCE | EUR | 8 | Décision 14:15 heure de Francfort, conférence 14:45 ; projections trimestrielles |
| BoE | GBP | 8 | Répartition des votes du comité (MPC) très suivie ; rapport de politique monétaire trimestriel |
| BoJ | JPY | 8 | Heure de publication variable (pendant la session asiatique) ; contrôle de la courbe historiquement |
| BNS | CHF | 4 | Interventions de change possibles |
| RBA | AUD | 8 | — |
| RBNZ | NZD | 7 | — |
| BoC | CAD | 8 | — |

Vérifier les dates exactes sur le site officiel de chaque banque (elles
publient leur calendrier annuel) et dans le calendrier économique du bot.

## 2. Avant la réunion : établir les attentes

1. Probabilité implicite du marché pour la décision (futures sur taux).
2. Consensus des économistes (calendrier économique).
3. Derniers discours : qui est faucon (hawkish), qui est colombe (dovish),
   qui vote cette année.
4. Données publiées depuis la dernière réunion (inflation, emploi).
5. Scénarios : décision attendue + ton attendu → réaction attendue de la
   devise et des rendements à 2 ans.

## 3. Lire le communiqué

- Comparer **mot à mot** au communiqué précédent (outil diff) : un adjectif
  change (« modéré » → « solide »), une phrase disparaît (« d'autres
  hausses pourraient être appropriées »).
- Repérer : évaluation de l'inflation, du marché du travail, de la
  croissance, des risques ; forward guidance ; votes dissidents.

```python
import difflib
def diff_statements(old: str, new: str) -> str:
    return "\n".join(difflib.unified_diff(old.split(". "), new.split(". "), lineterm="", n=0))
```

## 4. Grille de scoring hawkish / dovish

Noter chaque élément de −2 (très dovish) à +2 (très hawkish) **par rapport
aux attentes** :

| Élément | Hawkish (+) | Dovish (−) |
|---|---|---|
| Décision | Hausse inattendue / baisse moindre | Baisse inattendue / hausse moindre |
| Guidance | Ouvre la porte à d'autres hausses | Signale une pause / des baisses |
| Inflation | « persistante », « au-dessus de la cible » | « en voie de normalisation » |
| Projections / dots | Plus de hausses, taux terminal plus haut | Moins de hausses |
| Votes | Dissidents pour plus de restriction | Dissidents pour assouplir |
| Bilan | QT accélérée | Fin de QT / QE |
| Conférence de presse | Ton ferme, refuse d'évoquer des baisses | Ouvre la porte aux baisses |

Score total > +3 → hawkish surprise (devise ↑, rendements 2 ans ↑) ;
< −3 → dovish surprise. Comparer au mouvement réel des rendements à 2 ans :
c'est le meilleur juge de la surprise.

## 5. Pendant l'événement (règles pour le bot)

- Pas de nouvelle position de 30 min avant à 30 min après la décision et
  la conférence de presse (le garde-fou bloque déjà via
  `blackout_news_minutes` si l'événement est « High » dans le calendrier).
- La première réaction (communiqué) est souvent **inversée** pendant la
  conférence de presse : ne pas trader le premier mouvement.
- Spreads très larges, glissements : le stop peut être exécuté bien
  au-delà de son niveau.

## 6. Après : intégrer au biais

- Mettre à jour le score fondamental de la devise (voir
  `macro-fundamentals-fx`).
- Le mouvement de fond post-réunion se joue souvent sur plusieurs jours :
  chercher des setups ICT dans le sens de la surprise.
- Noter dans `lecons.md` les réactions observées.

## 7. Discours et minutes

- Classer chaque intervenant (faucon / centriste / colombe) et son droit
  de vote. Un faucon qui devient prudent est un signal fort ; une colombe
  qui reste prudente ne l'est pas.
- Les minutes peuvent nuancer une réunion : relire les passages sur
  « la majorité des membres ».

## 8. Interventions de change

- Japon (ministère des Finances) et Suisse (BNS) interviennent
  historiquement. Signaux d'alerte : discours sur des mouvements
  « excessifs », « spéculatifs », « check de taux ».
- Effet : mouvement violent de plusieurs figures contre la tendance ;
  réduire la taille ou éviter la paire quand le risque monte.

## 9. Sortie attendue

```
FOMC 2026-12-16 — décision 14:00 NY (19:00 UTC)
Attendu : statu quo (probabilité 92 %), ton neutre
Réel : statu quo ; communiqué retire « further policy firming » ; dots : 2 baisses en 2027 (vs 1 attendue)
Score : décision 0 | guidance −2 | inflation −1 | dots −2 | votes 0 | bilan 0 | conférence −1 → −6 = dovish surprise
Réaction : US 2 ans −12 pb, DXY −0,8 %
Biais : USD baissier sur plusieurs jours ; chercher des achats EUR/USD et GBP/USD sur retracements ICT
```

## 10. Pièges

- Lire la décision sans les attentes.
- Trader la première minute.
- Oublier les fuseaux horaires (BoJ en Asie, BCE en Europe, Fed le soir en
  Europe).
