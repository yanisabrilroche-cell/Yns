# Bot de trading — mode DÉMO uniquement

Bot en Python qui, à chaque cycle, collecte les données de marché, demande une
décision à Claude (avec recherche web), la fait valider par un **garde-fou en
code** basé sur `regles.md`, l'exécute sur un **compte de démo**, la consigne
dans un journal et envoie une alerte.

> ⚠️ Projet pédagogique. Aucun compte réel n'est supporté : le simulateur est
> démo par construction et l'adaptateur OANDA est figé sur le serveur
> `api-fxpractice.oanda.com` (toute autre adresse est refusée avant chaque ordre).

## Architecture

| # | Module | Fichier |
|---|--------|---------|
| 1 | Connexion courtier (lecture, puis ordres) | `tradingbot/broker/` — `paper.py` (simulateur), `oanda.py` (démo OANDA) |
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
3. **Garde-fou** : instruments autorisés, taille max, stop obligatoire et du
   bon côté, distance du stop, risque max par trade (converti dans la devise
   du compte ; conversion inconnue ⇒ refus), positions max, une position par
   instrument, trades max par jour, perte journalière max, heures/jours de
   trading, blackout ±30 min autour des annonces à fort impact, objectif
   (take profit) obligatoire et du bon côté, R:R minimum (2 par défaut),
   ouverture seulement dans les kill zones Londres (02:00–05:00) et New York
   (07:00–11:00), en heure de New York (heure d'été gérée).
   Les limites sont lues dans le bloc ` ```yaml regles ` de `regles.md`.
4. **Toute réponse douteuse de Claude devient `HOLD`** : JSON invalide,
   refus, réponse tronquée, erreur API.
5. **Arrêt d'urgence** : bouton sur chaque message Telegram, commandes
   `/stop` `/status` `/resume` (seul `TELEGRAM_CHAT_ID` est écouté), ou
   `python -m tradingbot stop`. Il ferme les positions et bloque tous les
   cycles jusqu'à `resume`. Il se déclenche aussi seul après 3 erreurs de
   cycle consécutives.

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

`BROKER=paper` (défaut) : simulateur local avec prix aléatoires, pour tester le
pipeline. `BROKER=oanda` : compte de démo OANDA (`OANDA_PRACTICE_TOKEN`,
`OANDA_PRACTICE_ACCOUNT_ID`). Pour un autre courtier, implémentez
`tradingbot/broker/base.py:Broker` et ajoutez-le à `make_broker`.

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

Claude reçoit ce résumé avec les 24 dernières bougies H1, et applique
`methode.md` : un score de confluence sur 100 (fondamentale 30, structure 25,
liquidité et déclencheur 25, timing et SMT 20). Il trade à partir de 60, à
demi-taille entre 60 et 74, sinon HOLD. Il fixe un stop au-delà du sweep et un
objectif sur la liquidité visée. `methode.md` est un résumé des skills du
plugin ci-dessous : modifiez-le pour changer la façon dont le bot raisonne.
Les limites dures restent dans `regles.md`, contrôlées par le garde-fou.

## Tests

```bash
python -m pytest -q
```

Aucun test n'appelle de service externe : Claude, OANDA, Telegram, SMTP et
les flux de données sont simulés.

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
