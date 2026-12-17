---
name: ict-time-sessions
description: Le temps dans la méthode ICT — kill zones (Asie, Londres, New York, London close), Silver Bullet, macros algorithmiques, Power of 3 / AMD, Judas swing, ouverture de minuit de New York (NY midnight open, true day open), profils hebdomadaires, conversion des horaires de New York en UTC avec l'heure d'été. À utiliser pour savoir QUAND chercher un trade, filtrer les heures du bot et caler regles.md.
---

# Le temps chez ICT

Chez ICT, **le temps prime sur le prix** : un setup valide hors kill zone
est un setup de moindre qualité. Toutes les heures ICT sont exprimées en
**heure de New York (America/New_York)**. Le bot et `regles.md` raisonnent
en **UTC** : convertir avec `zoneinfo`, jamais avec un décalage fixe
(l'heure d'été change l'écart : UTC−5 en hiver, UTC−4 en été ; et les dates
de changement diffèrent entre les États-Unis et l'Europe).

```python
from datetime import datetime, time
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")

def ny_to_utc(day, hh, mm=0):
    return datetime.combine(day, time(hh, mm), NY).astimezone(ZoneInfo("UTC"))
```

## 1. Kill zones (heure de New York)

| Kill zone | Heures NY | UTC (hiver) | UTC (été) | Usage |
|---|---|---|---|---|
| Asie | 20:00–00:00 | 01:00–05:00 | 00:00–04:00 | Range, rarement le mouvement du jour (sauf JPY/AUD/NZD) |
| **Londres** | 02:00–05:00 | 07:00–10:00 | 06:00–09:00 | Souvent le plus haut ou le plus bas du jour |
| **New York** (forex) | 07:00–10:00 | 12:00–15:00 | 11:00–14:00 | Continuation ou retournement, news 08:30 |
| New York (indices) | 08:30–11:00 | 13:30–16:00 | 12:30–15:00 | Ouverture cash 09:30 |
| London close | 10:00–12:00 | 15:00–17:00 | 14:00–16:00 | Prises de profit, retracements |

## 2. Silver Bullet (fenêtres d'une heure, NY)

- 03:00–04:00 (Londres)
- 10:00–11:00 (matinée NY)
- 14:00–15:00 (après-midi NY)

Modèle : dans la fenêtre, attendre une prise de liquidité puis un
déplacement qui crée un FVG **orienté vers le draw on liquidity** ; entrer
au retour dans le FVG ; cible = liquidité la plus proche ; trade bouclé
sans traîner.

## 3. Macros algorithmiques (NY)

Fenêtres de ~20 minutes où ICT observe des mouvements calibrés :
02:33–03:00, 04:03–04:30, 08:50–09:10, 09:50–10:10, 10:50–11:10,
11:50–12:10, 13:10–13:40, 15:15–15:45. À traiter comme une **hypothèse à
tester**, pas comme une loi.

## 4. Niveaux d'ouverture de référence

- **NY midnight open** (00:00 NY) : prix d'ouverture du « vrai » jour ICT.
  Biais haussier ⇒ acheter **sous** l'ouverture de minuit (discount
  intraday) ; biais baissier ⇒ vendre **au-dessus**.
- **08:30 NY open** : référence pour la session NY (news).
- **Ouverture hebdo** (dimanche 18:00 NY) : même logique à l'échelle de la
  semaine.
- **Ouverture mensuelle / trimestrielle** : idem à plus grande échelle.

## 5. Power of 3 (AMD) et Judas swing

Chaque bougie (jour, semaine) se décompose en :
1. **Accumulation** : range (souvent l'Asie).
2. **Manipulation** : faux mouvement contre le biais, qui prend la
   liquidité (le **Judas swing**, souvent en début de Londres).
3. **Distribution** : vrai mouvement du jour vers le DOL.

Jour haussier type : ouverture → baisse sous l'ouverture de minuit (Judas)
→ formation du plus bas en Londres → hausse jusqu'au DOL en NY → clôture
près du plus haut.

## 6. Profils hebdomadaires

| Profil | Description |
|---|---|
| Classique haussier | Plus bas de la semaine lundi / mardi, puis hausse |
| Retournement de milieu de semaine | Plus bas mercredi, souvent autour d'une news majeure |
| Consolidation puis expansion jeudi | Range lun–mer, mouvement jeudi (souvent avec news) |
| Vendredi | Prises de profit ; éviter les entrées l'après-midi NY |

Le **NFP** (1er vendredi du mois, 08:30 NY) : ICT recommande de ne pas
trader avant la publication ; la semaine du NFP est souvent plus calme
avant le vendredi.

## 7. Jours à éviter (règle prudente pour le bot)

- Jours fériés US / UK (liquidité faible, mouvements erratiques).
- Avant et pendant FOMC (14:00 NY) et conférence de presse (14:30 NY).
- Vendredi après 12:00 NY.
- Lundi en Asie (gaps du week-end).

## 8. Application au bot

`regles.md` contient `heures_trading_utc: [7, 20]`. Pour une approche ICT
stricte, remplacer par les kill zones converties en UTC (attention à
l'heure d'été : soit une plage large qui couvre les deux régimes, soit une
évolution du garde-fou pour accepter des plages exprimées en heure de New
York). Toute modification de `regles.md` doit rester dans le bloc YAML.

## 9. Sortie attendue

```
Contexte temporel — mercredi 2026-12-17, 06:10 UTC (01:10 NY, heure d'hiver)
NY midnight open : 1.0921 (prix 1.0906 → sous l'ouverture = discount intraday)
Kill zone en cours : aucune ; Londres commence à 07:00 UTC
Prochaine Silver Bullet : 08:00–09:00 UTC (03:00–04:00 NY)
News : CPI US 13:30 UTC (08:30 NY) → pas de nouvelle position 13:00–14:00 UTC
Profil hebdo probable : plus bas formé mardi, recherche d'achats
```

## 10. Pièges

- Oublier l'heure d'été (écart UTC/NY de 4 ou 5 h selon la date, avec des
  semaines décalées entre Europe et États-Unis en mars et novembre).
- Appliquer les horaires indices au forex.
- Forcer un trade parce qu'on est dans la kill zone sans setup valide.
