---
name: cot-positioning
description: Positionnement des intervenants — rapports COT de la CFTC (Commitments of Traders, Legacy et Traders in Financial Futures), net non-commercial / leveraged funds / asset managers, COT index, extrêmes de positionnement, sentiment retail (contrarian), open interest et options (put/call, risk reversals). Sources gratuites et méthode de lecture pour le forex et les indices. À utiliser pour savoir si un mouvement est surchargé ou pour donner un contexte de flux de moyen terme.
---

# Positionnement (COT, sentiment, open interest)

L'orderflow intraday (voir `orderflow-analysis`) dit qui agit maintenant ;
le positionnement dit **qui est déjà placé** et à quel point. Un marché où
tout le monde est déjà acheteur a peu d'acheteurs restants.

## 1. Rapport COT (CFTC) — gratuit

- Publié chaque **vendredi 15:30 heure de New York**, avec les positions
  **du mardi** précédent (3 jours de retard).
- Source : site de la CFTC (rapports « Legacy » et « Traders in Financial
  Futures », TFF, pour les devises et indices). Archives historiques en
  téléchargement gratuit.
- Contrats utiles : EURO FX, BRITISH POUND, JAPANESE YEN, SWISS FRANC,
  CANADIAN DOLLAR, AUSTRALIAN DOLLAR, NZ DOLLAR, USD INDEX, E-MINI S&P 500,
  NASDAQ-100, GOLD, CRUDE OIL.

### Catégories
| Rapport | Catégorie | Lecture |
|---|---|---|
| Legacy | **Non-commercials** (spéculateurs) | Suivent la tendance ; extrêmes = risque de retournement |
| Legacy | Commercials (couvreurs) | Contrariens ; souvent « smart money » aux extrêmes |
| TFF | **Leveraged funds** (hedge funds, CTA) | Spéculatifs, rapides |
| TFF | **Asset managers** | Positions de fond, plus lentes |
| TFF | Dealers | Teneurs de marché, contreparties |

### Indicateurs
- **Position nette** = longs − shorts d'une catégorie.
- **Variation hebdo** de la position nette : flux récent.
- **COT index** (0–100) : position de la nette actuelle dans son range sur
  `N` semaines (souvent 26, 52 ou 156).

```python
def cot_index(net_positions, n=52):
    window = net_positions[-n:]
    lo, hi = min(window), max(window)
    return 100 * (net_positions[-1] - lo) / (hi - lo) if hi != lo else 50.0
```

Lecture : COT index des spéculateurs > 90 → positionnement acheteur
extrême (risque de retournement baissier si le prix cale) ; < 10 →
positionnement vendeur extrême. Ce n'est **pas un signal de timing** : un
extrême peut durer des semaines. Il sert de **filtre** (éviter d'acheter
avec la foule à 95) et de contexte pour le biais HTF d'ICT.

Attention aux signes pour le JPY, le CHF et le CAD : un net long sur le
contrat JAPANESE YEN = acheteur de **yen** = vendeur d'USD/JPY.

## 2. Sentiment retail (contrarian)

Plusieurs courtiers publient gratuitement le pourcentage de clients
acheteurs / vendeurs par paire (pages « sentiment » ou « positions
ouvertes » publiques). Lecture contrariante : > 70 % des clients retail
acheteurs → biais baissier (et inversement). Plus fiable quand le prix va
contre la foule depuis plusieurs jours.

## 3. Open interest (futures)

| Prix | Open interest | Lecture |
|---|---|---|
| ↑ | ↑ | Nouveaux acheteurs : hausse saine |
| ↑ | ↓ | Rachats de vendeurs (short covering) : hausse fragile |
| ↓ | ↑ | Nouveaux vendeurs : baisse saine |
| ↓ | ↓ | Liquidation d'acheteurs : baisse qui s'essouffle |

## 4. Options

- **Put/call ratio** (indices) : extrêmes = sentiment excessif.
- **Risk reversals 25-delta** (devises) : prime des calls vs puts ; un
  risk reversal très négatif sur EUR/USD = forte demande de protection
  contre la baisse.
- **Grosses expirations d'options** (« option expiries », souvent citées
  dans les news forex à 10:00 NY) : le prix est souvent attiré par les gros
  strikes avant l'expiration.
- **Gamma des dealers** (indices) : gamma positif = marché qui se
  stabilise ; gamma négatif = mouvements amplifiés.

## 5. Procédure

1. Chaque samedi : relever COT (net, variation, COT index 52 sem.) pour
   chaque devise tradée et l'USD.
2. Construire un tableau de force relative : devise la plus achetée vs la
   plus vendue.
3. Croiser avec le biais technique et fondamental : on privilégie les
   paires où la devise forte (fondamentaux) n'est **pas encore** en
   positionnement extrême.
4. Noter les extrêmes dans `lecons.md` / la raison des décisions.

## 6. Sortie attendue

```
COT au mardi 2026-12-15 (publié 2026-12-18)
EUR — leveraged funds net +78 400 (+6 200 sur la semaine), COT index 52 sem. 91 → long extrême
JPY — leveraged funds net −112 000, COT index 4 → short yen extrême (risque de rachat de yen = baisse d'USD/JPY)
Sentiment retail EUR/USD : 68 % vendeurs → contrarien haussier
Conclusion : biais haussier EUR/USD toujours soutenu par le flux, mais positionnement chargé → tailles réduites, prises de profit plus rapides
```

## 7. Pièges

- Utiliser le COT comme signal d'entrée : il a 3 jours de retard et sert
  de contexte.
- Confondre catégories Legacy et TFF.
- Oublier le sens des contrats (yen, franc).
