# Règles de trading

Ce fichier est lu par **deux** lecteurs :

1. **Claude** (moteur de décision) lit tout le fichier, prose comprise.
2. **Le garde-fou en code** (`tradingbot/guard.py`) lit uniquement le bloc
   ` ```yaml regles ` ci-dessous. C'est lui qui fait foi : tout ordre qui viole
   une de ces limites est refusé, quoi que Claude ait décidé.

Si vous modifiez une limite, modifiez-la **dans le bloc YAML**.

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
