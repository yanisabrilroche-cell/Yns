# Règles de trading

Ce fichier est lu par **deux** lecteurs :

1. **Claude** (moteur de décision) lit tout le fichier, prose comprise.
2. **Le garde-fou en code** (`tradingbot/guard.py`) lit uniquement le bloc
   ` ```yaml regles
mode: demo                       # seule valeur acceptée

# --- Instruments -------------------------------------------------------------
# Forex, métaux et crypto : liste fermée. Actions et ETF US : voir plus bas.
instruments_autorises: [EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF,
                        XAU_USD, XAG_USD, BTC_USD, ETH_USD]
actions_autorisees: toutes       # "toutes" (filtrées par liquidité) ou une liste de tickers
actions_interdites: []           # tickers bannis, ex. [GME, AMC]
# Sur MetaTrader (CFD), le volume réel est souvent inconnu : seules ces actions et ces ETF
# très liquides sont alors acceptés. Ailleurs, le filtre de volume ci-dessous s'applique.
actions_liquidite_garantie: [AAPL, MSFT, NVDA, AMZN, GOOGL, GOOG, META, TSLA, AVGO, BRK.B, JPM, V, MA,
                             XOM, CVX, COP, SLB, HAL, OXY, LMT, NOC, RTX, GD, BA, DAL, UAL, AAL,
                             WMT, COST, PG, KO, PEP, JNJ, UNH, LLY, MRK, PFE, ABBV, BAC, WFC, GS, MS,
                             AMD, INTC, NFLX, ORCL, CRM, ADBE, DIS, CAT, DE, FCX, NEM,
                             SPY, QQQ, IWM, DIA, GLD, SLV, USO, XLE, XLF, XLK, ITA, JETS, TLT]
action_prix_min: 5               # pas de penny stocks
action_volume_moyen_min_usd: 20000000  # au moins 20 M$ échangés par jour (moyenne 20 jours)
actions_vente_decouvert: false   # pas de vente à découvert d'actions
crypto_vente_decouvert: false    # pas de vente à découvert de crypto

# --- Note des trades (methode.md) ----------------------------------------------
etoiles_min: 4                   # seuls les trades 4 et 5 étoiles sont exécutés
risque_par_etoiles_pct: {4: 1.0, 5: 1.5}   # perte max au stop selon la note, en % du compte

# --- Risque ----------------------------------------------------------------------
risque_max_par_trade_pct: 1.5    # plafond absolu, quelle que soit la note
risque_max_par_theme_pct: 3.0    # positions sur le même pari (ex. pétrole), risque cumulé
risque_total_max_pct: 5.0        # toutes positions ouvertes, risque cumulé
gap_actions_pct: 2.0             # actions : on ajoute 2 % de gap possible au risque du stop
taille_max_unites: 100000        # forex uniquement (unités de devise)
exposition_max_par_position_pct: {metal: 200, crypto: 25, action: 25}  # montant engagé max, en % du compte
levier_max_actions_crypto: 1.0   # actions + crypto engagées ≤ 1 × le compte : aucun levier

# --- Stops et objectifs ------------------------------------------------------------
stop_obligatoire: true
distance_stop_min_pct: {forex: 0.05, metal: 0.1, crypto: 0.5, action: 0.5}
distance_stop_max_pct: {forex: 2.0, metal: 3.0, crypto: 10.0, action: 10.0}
objectif_obligatoire: true       # chaque BUY/SELL doit fixer un take profit
ratio_rr_min: 2.0                # gain visé ≥ 2 fois le risque (distance objectif / distance stop)

# --- Portefeuille et pertes --------------------------------------------------------
positions_ouvertes_max: 5
une_position_par_instrument: true
trades_max_par_jour: 6
perte_max_journaliere_pct: 2.0   # au-delà, plus aucune nouvelle position du jour
arret_perte_journaliere_pct: 3.0 # au-delà, ARRÊT D'URGENCE : tout est fermé, alerte envoyée
arret_drawdown_pct: 10.0         # baisse de 10 % depuis le plus haut du compte : ARRÊT D'URGENCE

# --- Horaires ------------------------------------------------------------------------
# Forex et métaux :
heures_trading_utc: [6, 21]      # ouverture de positions entre 06:00 et 21:00 UTC
jours_trading: [0, 1, 2, 3, 4]   # 0 = lundi ... 4 = vendredi
kill_zones_ny: [[2, 5], [7, 11]] # et seulement en kill zone Londres ou New York (heure de New York)
# Actions : bourse US ouverte, en évitant les 15 premières et dernières minutes.
horaires_actions_ny: ["09:45", "15:45"]
# Crypto : 24 h/24, 7 j/7.

blackout_news_minutes: 30        # pas d'ouverture ±30 min autour d'une annonce à fort impact
```yaml regles
mode: demo                       # seule valeur acceptée
instruments_autorises: [EUR_USD, GBP_USD, USD_JPY]
taille_max_unites: 10000         # taille maximale d'un ordre, en unités
risque_max_par_trade_pct: 1.0    # perte max au stop, en % de la valeur du compte
stop_obligatoire: true
distance_stop_min_pct: 0.05      # stop pas plus proche que 0,05 % du prix
distance_stop_max_pct: 2.0       # stop pas plus loin que 2 % du prix
positions_ouvertes_max: 2
une_position_par_instrument: true
trades_max_par_jour: 5
perte_max_journaliere_pct: 2.0   # au-delà, plus aucune nouvelle position du jour
heures_trading_utc: [7, 20]      # ouverture de positions entre 07:00 et 20:00 UTC
jours_trading: [0, 1, 2, 3, 4]   # 0 = lundi ... 4 = vendredi
blackout_news_minutes: 30        # pas d'ouverture ±30 min autour d'une annonce à fort impact
objectif_obligatoire: true       # chaque BUY/SELL doit fixer un take profit
ratio_rr_min: 2.0                # gain visé ≥ 2 fois le risque (distance objectif / distance stop)
kill_zones_ny: [[2, 5], [7, 11]] # ouverture seulement en kill zone Londres ou New York (heure de New York)
```

## Principes (pour Claude)

- Dans le doute, `HOLD`. Ne pas trader est toujours une option valide.
- Chaque position a un stop placé à un niveau technique justifiable
  (plus bas/plus haut récent, ATR), jamais arbitraire.
- Ne jamais augmenter une position perdante.
- Calculer la taille pour que la perte au stop reste sous la limite de risque.
- Citer dans `raison` les éléments (prix, news, calendrier) qui motivent la décision.
- Deux positions sur le même pari (pétrole long et une pétrolière, par exemple)
  portent le même `theme` : leur risque s'additionne.
- Une action ne se négocie que pendant la séance US. Le risque d'une action
  inclut un gap possible à l'ouverture : prévoir une taille plus petite qu'en forex.
- Au-delà de 3 % de perte dans la journée ou de 10 % depuis le plus haut du
  compte, le bot s'arrête seul et ferme tout. Il ne reprend qu'avec `resume`.
