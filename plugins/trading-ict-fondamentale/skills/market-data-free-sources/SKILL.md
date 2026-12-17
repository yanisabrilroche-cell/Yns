---
name: market-data-free-sources
description: Catalogue des sources de données de marché gratuites ou avec offre gratuite — news (RSS officiels et médias, alternatives gratuites aux fils payants comme MT Newswires), calendrier économique, séries macro (FRED, BCE, Eurostat, BLS, Banque mondiale, FMI), dépôts réglementaires (SEC EDGAR), COT (CFTC), prix (courtier démo, offres gratuites d'Alpha Vantage, FMP, Finnhub), avec limites, conditions et manière de les brancher dans le bot (tradingbot/data.py, NEWS_FEEDS, .env, réseau). À utiliser pour choisir ou ajouter une source de données sans payer.
---

# Sources de données gratuites

Vérifier les **conditions d'utilisation** et les **limites** de chaque
source sur son site au moment de l'utiliser : elles changent. Ne jamais
mettre une clé dans le code : `.env` uniquement.

## 1. News — alternatives gratuites aux fils payants

Aucun fil gratuit n'équivaut à un fil professionnel temps réel comme MT
Newswires (vitesse, exhaustivité, licence). Combinaison gratuite la plus
proche :

| Source | Contenu | Comment |
|---|---|---|
| Flux RSS des banques centrales (Fed, BCE, BoE, BoJ, BNS, RBA, RBNZ, BoC) | Communiqués, discours, minutes : **source primaire**, plus rapide que la presse pour ces sujets | Ajouter les URL RSS officielles dans `NEWS_FEEDS` (vérifier les adresses sur chaque site, rubrique « RSS ») |
| Flux RSS des offices statistiques (BLS, BEA, Eurostat, ONS…) | Publications de données | Idem |
| Communiqués des gouvernements et ministères des Finances | Budget, interventions de change, sanctions | RSS ou pages officielles |
| SEC EDGAR (flux des derniers dépôts) | Dépôts d'entreprises US (8-K = événements importants) | Gratuit ; exige un User-Agent identifiant l'application (voir règles d'accès de la SEC) |
| Flux RSS des sites d'information forex / finance | Titres et analyses | Déjà dans `.env.example` (`NEWS_FEEDS`) ; respecter leurs conditions |
| Recherche web de Claude | Vérification et contexte à la demande | Déjà active dans le moteur de décision |
| API de news d'Alpha Vantage (offre gratuite, nombre d'appels limité) | Titres + score de sentiment par ticker / thème | Connecteur claude.ai « Alpha Vantage », ou API avec clé gratuite |
| Finnhub, FMP (offres gratuites limitées) | News de marché, calendrier | Clé gratuite |

## 2. Calendrier économique

- Flux JSON hebdomadaire ForexFactory : déjà branché (`CALENDAR_URL`).
- FMP (offre gratuite limitée) : calendrier économique via API, et via le
  connecteur claude.ai « FMP ».
- Calendriers officiels : chaque banque centrale publie ses dates de
  réunion ; BLS / BEA publient leur calendrier annuel.

## 3. Séries macroéconomiques

| Source | Contenu | Accès |
|---|---|---|
| FRED (Fed de Saint-Louis) | Des centaines de milliers de séries : taux, rendements, inflation, emploi, change | API gratuite avec clé |
| Portail de données de la BCE | Taux, agrégats monétaires, change, statistiques zone euro | API gratuite sans clé |
| Eurostat | Statistiques européennes | API gratuite |
| BLS | CPI, emploi | API gratuite (clé gratuite pour plus de requêtes) |
| Banque mondiale, FMI | Données pays de long terme | API gratuites |
| Oxford Economics (connecteur) | Analyses premium | **Payant** |

## 4. Positionnement

- CFTC : rapports COT hebdomadaires et historiques, **gratuits** (voir
  `cot-positioning`).
- Sentiment retail : pages publiques de certains courtiers.

## 5. Prix et volumes

- **Courtier démo** (OANDA practice) : prix et bougies forex gratuits avec
  un compte démo — déjà branché.
- Alpha Vantage, FMP, Finnhub (offres gratuites) : actions, indices,
  forex, matières premières, avec limites d'appels.
- Futures (pour l'orderflow réel) : flux CME généralement **payants** ;
  données différées parfois gratuites selon la plateforme.

## 6. Connecteurs claude.ai avec offre gratuite

- **Alpha Vantage** : actions, options, fondamentaux, résultats, dépôts
  SEC, indices, **news et sentiment**, change, matières premières,
  indicateurs techniques et économiques. Offre gratuite avec clé.
- **FMP** : données de marché, **calendrier**, **COT**
  (`commitmentOfTraders`), matières premières, entreprises. Offre gratuite
  limitée.
Ces connecteurs servent à Claude dans la conversation ; pour le bot, il
faut appeler leurs API depuis `tradingbot/data.py`.

## 7. Brancher une source dans le bot

1. Ajouter la clé dans `.env` (et un exemple vide dans `.env.example`).
2. Ajouter un champ dans `tradingbot/config.py`.
3. Écrire une fonction `fetch_xxx(client) -> (données, erreurs)` dans
   `tradingbot/data.py` qui **échoue en douceur** (liste vide + message),
   comme `fetch_news` et `fetch_calendar`.
4. L'ajouter au `MarketSnapshot` pour que Claude la voie.
5. Écrire un test avec `httpx.MockTransport` dans `tests/test_data.py`.
6. Réseau : si le bot tourne dans une session cloud Claude Code, l'hôte
   doit être autorisé dans les paramètres réseau de l'environnement.

## 8. Pièges

- Dépasser les limites d'appels gratuites (cycle toutes les 15 min ×
  plusieurs sources) : mettre en cache, espacer.
- Redistribuer des données sous licence.
- Se fier à une source non officielle pour une décision importante.
