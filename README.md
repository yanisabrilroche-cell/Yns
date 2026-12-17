# Bot de trading — mode DÉMO uniquement

Bot en Python qui, à chaque cycle, collecte les données de marché, demande une
décision à Claude (avec recherche web), la fait valider par un **garde-fou en
code** basé sur `regles.md`, l'exécute sur un **compte de démo**, la consigne
dans un journal et envoie une alerte.

Il trade le forex, l'or et l'argent, la crypto (BTC, ETH) et les actions et
ETF américains, en combinant analyse technique ICT et lecture des événements
(géopolitique, banques centrales, chocs d'offre).

> ⚠️ Projet pédagogique. Aucun compte réel n'est supporté : le simulateur est
> démo par construction, l'adaptateur OANDA est figé sur
> `api-fxpractice.oanda.com` et l'adaptateur Alpaca sur
> `paper-api.alpaca.markets` (toute autre adresse est refusée avant chaque ordre).

## Architecture

| # | Module | Fichier |
|---|--------|---------|
| 1 | Connexion courtier (lecture, puis ordres) | `tradingbot/broker/` — `paper.py` (simulateur), `oanda.py` (démo OANDA), `alpaca.py` (paper Alpaca), `router.py` (les deux) |
| 1b | Classes d'actifs : forex, métal, crypto, action | `tradingbot/instruments.py` |
| 2 | Données : prix D1/H1/M15, news RSS, calendrier économique | `tradingbot/data.py` |
| 2b | Analyse ICT/SMT calculée en code (structure, FVG, sessions, kill zones, SMT) | `tradingbot/analysis.py` |
| 3 | Décision Claude + recherche web → JSON | `tradingbot/decision.py`, `tradingbot/models.py` |
| 4 | Garde-fou (refuse tout ordre hors `regles.md`) | `tradingbot/guard.py` |
| 5 | Exécution | `tradingbot/executor.py` |
| 6 | Journal JSONL | `tradingbot/journal.py` → `data/journal.jsonl` |
| 7 | Planificateur | `tradingbot/scheduler.py` |
| 8 | Alertes Telegram / e-mail + arrêt d'urgence | `tradingbot/notifier.py`, `tradingbot/killswitch.py` |

Cycle : `données → Claude → garde-fou → exécution → journal → alerte`
(`tradingbot/bot.py`).

### Sécurités, de la plus externe à la plus interne

1. **Lecture seule par défaut** : `TRADING_ENABLED=false` → les décisions
   sont calculées, validées et journalisées, mais aucun ordre n'est envoyé.
2. **Démo uniquement** : `assert_demo()` au démarrage et avant chaque ordre.
3. **Garde-fou** (bloc ` ```yaml regles ` de `regles.md`) :
   - note minimale de 4 étoiles ; risque au stop de 1 % du compte à 4 étoiles,
     1,5 % à 5 étoiles ;
   - risque cumulé plafonné par thème (3 %, un même pari décliné sur plusieurs
     instruments) et au total (5 %) ;
   - stop et objectif obligatoires, du bon côté, distance du stop par classe
     d'actifs, R:R d'au moins 2 ;
   - actions : liquidité minimale (20 M$ échangés par jour), prix minimal
     (pas de penny stocks), 2 % de gap ajoutés au risque, séance US
     uniquement (09:45–15:45 New York), pas de vente à découvert ;
   - actions et crypto : 25 % du compte au plus par position, et aucun levier
     (montant engagé total ≤ valeur du compte) ;
   - forex et or : kill zones Londres (02:00–05:00) et New York (07:00–11:00),
     en heure de New York (heure d'été gérée) ; crypto : 24 h/24 ;
   - positions max, une position par instrument, trades max par jour, perte
     journalière max, blackout ±30 min autour des annonces à fort impact ;
   - risque non convertible dans la devise du compte ⇒ refus.
4. **Toute réponse douteuse de Claude devient `HOLD`** : JSON invalide,
   refus, réponse tronquée, erreur API.
5. **Arrêt d'urgence** : bouton sur chaque message Telegram, commandes
   `/stop` `/status` `/resume` (seul `TELEGRAM_CHAT_ID` est écouté), ou
   `python -m tradingbot stop`. Il ferme les positions et bloque tous les
   cycles jusqu'à `resume`. Il se déclenche aussi seul après 3 erreurs de
   cycle consécutives, après 3 % de perte dans la journée, ou après 10 % de
   baisse depuis le plus haut du compte.
6. **Sorties surveillées** : à chaque cycle, le bot ferme une position dont
   l'objectif ou le stop est atteint si le courtier ne l'a pas fait (cas de la
   crypto chez Alpaca, qui n'accepte pas d'ordre d'objectif).

## Installation

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # puis remplir .env (jamais commité)
```

Clé Claude : `ant auth login` ou `ANTHROPIC_API_KEY` dans `.env`.

## Utilisation

```bash
python -m tradingbot check     # 1) tester la connexion courtier, lecture seule
python -m tradingbot once      # 2) un cycle (en lecture seule tant que TRADING_ENABLED=false)
python -m tradingbot run       # 3) boucle toutes les CYCLE_MINUTES
python -m tradingbot status
python -m tradingbot stop      # arrêt d'urgence + fermeture des positions
python -m tradingbot resume
```

Démarche conseillée : `check` → plusieurs jours de `run` en lecture seule →
relire `data/journal.jsonl`, compléter `lecons.md` → seulement ensuite
`TRADING_ENABLED=true` (toujours sur un compte démo).

## Courtier

| `BROKER` | Courtier | Instruments |
|---|---|---|
| `paper` (défaut) | simulateur local, prix aléatoires | tous, pour tester le pipeline |
| `oanda` | compte de démo OANDA (`OANDA_PRACTICE_TOKEN`, `OANDA_PRACTICE_ACCOUNT_ID`) | forex, or (`XAU_USD`), argent |
| `alpaca` | compte paper Alpaca (`ALPACA_PAPER_KEY_ID`, `ALPACA_PAPER_SECRET_KEY`) | actions et ETF US, crypto (`BTC_USD`) |
| `mixte` | OANDA + Alpaca, chaque ordre part vers le bon courtier | tout |

Avec `mixte`, le garde-fou mesure le risque en % de la somme des deux comptes,
qui doivent être dans la même devise.

Chez Alpaca :
- une action est achetée avec un ordre « bracket » : stop et objectif posés
  chez le courtier, valables jusqu'à annulation ;
- une crypto est achetée au marché, puis protégée par un ordre stop-limite ;
  l'objectif est surveillé par le bot ;
- les données gratuites viennent du flux IEX, qui n'a pas toujours de cotation :
  le bot prend alors le dernier échange.

Pour un autre courtier, implémentez `tradingbot/broker/base.py:Broker` et
ajoutez-le à `make_broker`.

## Appel à Claude

Modèle `claude-opus-5-5` (`CLAUDE_MODEL`), réflexion adaptative, effort
`high` (`CLAUDE_EFFORT`), outil serveur `web_search` (5 recherches max par
cycle), `regles.md` + `methode.md` + `lecons.md` dans le prompt système (mis
en cache), et les 20 dernières entrées du journal. Le repli serveur (`fallbacks: "default"`)
est activé : si le modèle décline, l'API rejoue la requête sur un modèle de
repli. Chaque cycle consomme des jetons facturés (avec recherche web) : un
cycle toutes les 15 min, c'est ~96 appels par jour.

## Méthode de trading

Avant chaque appel à Claude, `tradingbot/analysis.py` calcule en code, sans
regarder le futur :
- la structure de marché D1, H1 et M15 (swings, BOS, CHoCH, tendance) ;
- le dealing range H1 et la zone premium / discount ;
- les fair value gaps H1 et M15 non invalidés, avec leur état (mitigé ou non) ;
- les niveaux de session (plus haut/bas de la veille, range asiatique,
  ouverture de minuit de New York) et s'ils ont été pris ;
- les equal highs / equal lows (liquidité) ;
- l'heure de New York et la kill zone active ;
- les corrélations H1 entre paires et les divergences SMT.

Claude reçoit ce résumé avec les 24 dernières bougies H1. Pendant le cycle, il
peut aussi :
- chercher sur le web (actualité, géopolitique, banques centrales) ;
- appeler l'outil `analyser_instrument` sur n'importe quel ticker hors de la
  liste surveillée (XOM, LMT, FRO, USO…) : prix, structure, FVG, 10 dernières
  bougies journalières, variation sur 30 jours, liquidité, ouverture du marché.
  8 analyses au maximum par cycle.

Il applique ensuite `methode.md`, qui note chaque trade de 1 à 5 étoiles sur
l'une de deux grilles :
- **grille A (ICT)** pour le trading technique : fond, structure, liquidité
  prise, déclencheur M15, timing et SMT ;
- **grille B (événement)** pour les actions, ETF et matières premières :
  catalyseur confirmé, pas encore dans les prix, confirmation des marchés liés,
  technique, qualité de l'entreprise.

La grille B suit la « chaîne de conséquences » d'un événement : par exemple un
blocage du détroit d'Ormuz fait monter le pétrole, les producteurs et les
armateurs de pétroliers, l'or et la défense, et fait baisser les compagnies
aériennes. Les positions d'un même pari portent le même `theme`, et leur risque
s'additionne.

`methode.md` est un résumé des skills du plugin ci-dessous : modifiez-le pour
changer la façon dont le bot raisonne. Les limites dures restent dans
`regles.md`, contrôlées par le garde-fou.

## Tests

```bash
python -m pytest -q
```

Aucun test n'appelle de service externe : Claude, OANDA, Alpaca, Telegram,
SMTP et les flux de données sont simulés.

## Plugin de skills de trading

Les 17 skills de trading sont regroupés dans le plugin
`trading-ict-fondamentale` (`plugins/trading-ict-fondamentale/`). Ce dépôt
sert aussi de marketplace de plugins. Pour l'installer dans Claude Code,
dans tous vos projets :

```
/plugin install trading-ict-fondamentale --marketplace yanisabrilroche-cell/Yns
```

Depuis un terminal : `claude plugin install trading-ict-fondamentale --marketplace yanisabrilroche-cell/Yns`.
Répondez `y` pour ajouter la marketplace, puis choisissez la portée. Le
dépôt étant privé, GitHub doit être configuré sur l'ordinateur qui installe.

Point d'entrée : le skill `trading-sommaire` résume les 16 autres et dit
lequel utiliser.

| Thème | Skills |
|---|---|
| Sommaire | `trading-sommaire` |
| ICT | `ict-market-structure`, `ict-liquidity`, `ict-pd-arrays`, `ict-time-sessions`, `ict-trade-model` |
| SMT | `smt-divergence` |
| Orderflow et positionnement | `orderflow-analysis`, `cot-positioning` |
| Fondamentale et informations publiques | `macro-fundamentals-fx`, `central-bank-analysis`, `economic-release-trading`, `news-impact-assessment`, `intermarket-analysis`, `market-data-free-sources` |
| Décision et revue | `trading-confluence-checklist`, `trading-bot-journal-review` |

Dans ce dépôt, les skills sont aussi chargés sans installation
(`.claude/skills` pointe vers le dossier du plugin). Ils servent à Claude
Code dans vos conversations ; le moteur de décision du bot ne les lit pas
directement : il lit `regles.md`, `methode.md` (leur version condensée),
`lecons.md` et le journal.
