---
name: intermarket-analysis
description: Analyse intermarchés — relations entre rendements obligataires (2 ans, 10 ans, courbe), dollar (DXY), devises, actions (S&P 500, Nasdaq), VIX, or, pétrole, cuivre, crédit, et lecture du régime de marché (risk-on, risk-off, reflation, stagflation, désinflation). Vérification des corrélations glissantes et détection de ruptures. À utiliser pour confirmer un biais, expliquer un mouvement par un autre marché ou détecter un changement de régime.
---

# Analyse intermarchés

## 1. Relations habituelles (à vérifier : elles changent selon le régime)

| Si… | Alors souvent… | Pourquoi |
|---|---|---|
| Rendements US 2 ans ↑ | USD ↑ (surtout vs JPY) | Différentiel de taux |
| Rendements US 10 ans réels ↑ | Or ↓, Nasdaq ↓ | Coût d'opportunité, actualisation |
| VIX ↑ (risk-off) | JPY, CHF, USD ↑ ; AUD, NZD ↓ ; actions ↓ | Fuite vers la qualité, débouclage du carry |
| Pétrole ↑ | CAD, NOK ↑ ; JPY, EUR ↓ (importateurs) ; inflation anticipée ↑ | Termes de l'échange |
| Cuivre ↑ | AUD ↑, rendements ↑ | Croissance mondiale |
| Écarts de crédit ↑ | Risk-off | Stress financier |
| Courbe 2s10s qui se repentifie après une inversion | Souvent proche d'un ralentissement / de baisses de taux | Cycle |

## 2. Régimes de marché

| Régime | Croissance | Inflation | Gagnants typiques |
|---|---|---|---|
| Risk-on / Goldilocks | ↑ | stable | Actions, AUD, NZD, devises émergentes |
| Reflation | ↑ | ↑ | Matières premières, CAD, NOK, valeurs cycliques ; obligations ↓ |
| Stagflation | ↓ | ↑ | Or, matières premières, USD ; actions ↓ |
| Désinflation / récession | ↓ | ↓ | Obligations, JPY, CHF, or ; actions ↓ |
| Risk-off aigu | — | — | USD, JPY, CHF, obligations d'État |

Indices simples : tendance du S&P 500 (au-dessus / sous sa moyenne 200
jours), niveau et tendance du VIX, direction des rendements à 2 ans,
direction du pétrole et du cuivre.

## 3. Corrélations glissantes et ruptures

```python
import numpy as np
def rolling_corr(a, b, n=60):
    ra, rb = np.diff(np.log(a)), np.diff(np.log(b))
    return [float(np.corrcoef(ra[i-n:i], rb[i-n:i])[0, 1]) for i in range(n, len(ra) + 1)]
```

- Une corrélation stable qui **casse** (ex. USD/JPY qui ne suit plus le
  10 ans US) signale un nouveau facteur (intervention, risk-off, flux) :
  chercher la news (voir `news-impact-assessment`).
- Divergence entre un actif et son moteur (ex. EUR/USD monte alors que
  l'écart de taux 2 ans se creuse en faveur de l'USD) : le mouvement est
  fragile, ou le marché anticipe autre chose.

## 4. Application aux paires tradées par le bot

- **EUR/USD** : écart 2 ans US − Allemagne, DXY, risque (léger).
- **GBP/USD** : écart 2 ans US − UK, risque, données UK.
- **USD/JPY** : 10 ans US (corrélation souvent forte), VIX (risk-off ⇒
  baisse), risque d'intervention.
- **AUD/USD** : actions mondiales, cuivre, minerai de fer, Chine.
- **USD/CAD** : pétrole (inverse), écart de taux US − Canada.
- **Or (XAU/USD)** : rendements réels US, USD, risque géopolitique.

## 5. Sortie attendue

```
Intermarchés — 2026-12-17 06:00 UTC
US 2 ans 3,95 % (−8 pb sur 5 j) | 10 ans 4,10 % | 2s10s +15 pb
DXY 101,2 (−1,1 % sur 5 j) | S&P 500 au-dessus de la MM200, VIX 14 | pétrole −3 % | or +1,5 % | cuivre +0,8 %
Régime : risk-on modéré, désinflation
Lecture : baisse des rendements US cohérente avec un USD faible → soutient un biais haussier EUR/USD et GBP/USD ; USD/JPY sous pression
Alerte : corrélation USD/JPY – 10 ans US 60 j tombée de 0,8 à 0,4 → facteur japonais (BoJ / intervention) à surveiller
```

## 6. Pièges

- Considérer une corrélation comme une loi.
- Utiliser des clôtures à des heures différentes (marchés aux horaires
  différents).
- Confondre rendement nominal et rendement réel pour l'or.
