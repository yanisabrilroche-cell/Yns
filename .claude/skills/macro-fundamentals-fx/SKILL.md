---
name: macro-fundamentals-fx
description: Analyse fondamentale macroéconomique des devises et des indices — différentiels de taux et anticipations, politique monétaire, inflation, croissance, emploi, balance courante, flux de capitaux, appétit pour le risque (risk-on / risk-off), devises refuges, carry trade, termes de l'échange, profil fondamental de chaque devise (USD, EUR, GBP, JPY, CHF, AUD, NZD, CAD). Produit un score de biais fondamental par devise et par paire. À utiliser pour donner un biais de fond à un trade ou vérifier qu'un setup technique n'est pas à contre-courant des fondamentaux.
---

# Fondamentaux macro (forex et indices)

Une paire de devises est le **rapport de deux économies**. Le biais
fondamental d'EUR/USD = force fondamentale de l'EUR − force de l'USD.

## 1. Le moteur n°1 : les taux et leurs anticipations

- Les devises suivent avant tout les **différentiels de taux attendus**,
  pas les taux actuels. Ce qui fait bouger une devise, c'est un
  **changement d'anticipations** (nouvelle donnée, nouveau discours).
- Indicateurs : rendements à 2 ans (sensibles à la politique monétaire),
  écart 2 ans US − 2 ans Allemagne pour EUR/USD, US − Japon pour USD/JPY,
  etc. ; probabilités de hausse/baisse implicites (contrats à terme sur
  taux, outils publics de type « FedWatch »).
- Règle : écart de taux qui s'élargit en faveur de la devise A → A
  s'apprécie, toutes choses égales.

## 2. Les autres moteurs

| Moteur | Effet habituel sur la devise | Données |
|---|---|---|
| Inflation au-dessus de la cible | Haussier (anticipe des hausses de taux) — sauf si la banque centrale est jugée en retard | CPI, PCE, HICP, IPC core |
| Croissance forte | Haussier | PIB, PMI, ventes au détail |
| Marché du travail tendu | Haussier | NFP, chômage, salaires, JOLTS, claims |
| Balance courante excédentaire | Soutien de long terme | Balance courante, commerciale |
| Risk-off | Haussier pour USD, JPY, CHF ; baissier pour AUD, NZD, CAD, émergents | VIX, actions, spreads de crédit |
| Matières premières en hausse | Haussier pour AUD (minerai, charbon), CAD (pétrole), NZD (laitier), NOK | Pétrole, minerai de fer, cuivre |
| Incertitude politique / budgétaire | Baissier | Élections, budgets, notations |
| Intervention de change | Mouvement brutal opposé à la tendance | Discours du ministère des Finances (Japon, Suisse) |

## 3. Profil de chaque devise

- **USD** : devise de réserve ; réagit aux données US (NFP, CPI, ISM) et au
  FOMC ; refuge en crise grave ; sensible au différentiel de croissance US
  vs reste du monde.
- **EUR** : BCE, HICP zone euro, PMI (Allemagne, France), écarts de taux
  souverains (Italie − Allemagne) ; souvent « anti-dollar ».
- **GBP** : BoE, CPI et salaires UK, politique budgétaire ; volatile.
- **JPY** : BoJ (politique très accommodante historiquement), rendements
  US (USD/JPY suit souvent le 10 ans US), refuge en risk-off, risque
  d'intervention du ministère des Finances quand le yen s'effondre ;
  devise de financement du carry trade.
- **CHF** : BNS, refuge, interventions possibles.
- **AUD** : RBA, Chine (croissance, minerai de fer), appétit pour le risque.
- **NZD** : RBNZ, produits laitiers, risque.
- **CAD** : BoC, pétrole, économie US.

## 4. Score fondamental par devise (grille reproductible)

Noter chaque critère de −2 (très baissier) à +2 (très haussier) :

| Critère | Question |
|---|---|
| Politique monétaire | La banque centrale est-elle plus restrictive que prévu ? |
| Anticipations de taux | Le marché ajoute-t-il ou retire-t-il des hausses ? (sur 4 semaines) |
| Surprise macro | Les données récentes battent-elles le consensus ? (indice de surprises) |
| Inflation | Au-dessus / en dessous de la cible et tendance |
| Croissance | PMI au-dessus / en dessous de 50 et tendance |
| Risque | Le régime risk-on / off favorise-t-il la devise ? |
| Positionnement | Déjà surchargé ? (voir `cot-positioning`, pénalité si extrême) |

`biais_paire = score(base) − score(cotation)` ; > +4 → biais haussier
fort, < −4 → baissier fort, entre −2 et +2 → neutre (privilégier les
setups techniques de range ou s'abstenir).

## 5. Horizon

Les fondamentaux donnent la **direction sur des jours / semaines** ; ils ne
donnent **pas** le point d'entrée. Combinaison recommandée : biais
fondamental + biais HTF technique (voir `ict-market-structure`) → entrée
ICT intraday.

## 6. Sources publiques gratuites

- Banques centrales : communiqués, procès-verbaux, projections (Fed, BCE,
  BoE, BoJ, BNS, RBA, RBNZ, BoC) — sites officiels et flux RSS.
- Statistiques : BLS et BEA (US), Eurostat, ONS (UK), Statistics Canada,
  ABS (Australie), e-Stat (Japon).
- Séries : FRED (Fed de Saint-Louis, clé API gratuite), base de données de
  la BCE, Banque mondiale, FMI.
- Calendrier : flux ForexFactory déjà utilisé par le bot.
Voir `market-data-free-sources` pour les adresses et les limites.

## 7. Sortie attendue

```
Biais fondamental EUR/USD — 2026-12-17
EUR : politique monétaire 0 | anticipations +1 | surprises +1 | inflation 0 | croissance −1 | risque 0 | positionnement −1 → 0
USD : politique monétaire +1 | anticipations −1 | surprises −1 | inflation +1 | croissance +1 | risque 0 | positionnement 0 → +1
Biais paire : −1 → neutre légèrement baissier
Événements clés : CPI US aujourd'hui 13:30 UTC, BCE jeudi
Conséquence : pas de biais fondamental fort ; ne trader que des setups techniques A+, taille réduite
```

## 8. Pièges

- Réagir à une donnée sans la comparer au **consensus** (voir
  `economic-release-trading`).
- Ignorer ce qui est déjà « dans les prix ».
- Confondre corrélations passagères et causalité.
- Toujours dater les informations et citer la source dans la `raison`.
