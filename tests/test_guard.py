from datetime import timedelta

import pytest

from tradingbot.broker import Account, Position, Quote
from tradingbot.data import EconomicEvent
from tradingbot.guard import GuardContext, RulesError, check, load_rules, parse_rules
from tradingbot.models import Decision

from .conftest import NOW, ROOT

RULES = load_rules(ROOT / "regles.md")


def ctx(**kw):
    base = dict(
        now=NOW,
        account=Account("USD", 10_000, 10_000, 0),
        positions=[],
        quote=Quote("EUR_USD", 1.0999, 1.1001, NOW),
        events=[],
        trades_today=0,
        day_start_nav=10_000,
    )
    base.update(kw)
    return GuardContext(**base)


def buy(**kw):
    d = dict(action="BUY", instrument="EUR_USD", taille=10_000, stop=1.0950, etoiles=4, raison="test")
    d.update(kw)
    # Objectif par défaut largement au-delà du prix (R:R confortable) pour ne pas gêner les autres tests
    if "objectif" not in kw and d["stop"] is not None:
        d["objectif"] = d["stop"] * (1.05 if d["action"] == "BUY" else 0.95)
    d.update(kw)
    return Decision(**d)


def test_valid_buy_is_approved():
    v = check(buy(), RULES, ctx())
    assert v.approved, v.violations


def test_hold_is_always_approved():
    assert check(Decision.hold("rien"), RULES, ctx()).approved


def test_kill_switch_blocks_everything():
    v = check(buy(), RULES, ctx(kill_switch=True))
    assert not v.approved and "arrêt d'urgence" in v.violations[0]


def test_instrument_not_allowed():
    v = check(buy(instrument="DOGE_USD"), RULES, ctx(quote=Quote("DOGE_USD", 1, 1, NOW)))
    assert not v.approved
    assert any("non autorisé" in x for x in v.violations)


def test_size_too_large():
    v = check(buy(taille=200_000, stop=1.0995), RULES, ctx())
    assert any("taille" in x for x in v.violations)


def test_missing_stop_refused():
    v = check(buy(stop=None), RULES, ctx())
    assert any("stop obligatoire" in x for x in v.violations)


def test_stop_on_wrong_side():
    assert not check(buy(stop=1.1050), RULES, ctx()).approved
    sell = buy(action="SELL", stop=1.0950)
    assert any("au-dessus" in x for x in check(sell, RULES, ctx()).violations)


def test_stop_too_close_and_too_far():
    assert any("trop proche" in x for x in check(buy(stop=1.10005), RULES, ctx()).violations)
    assert any("trop loin" in x for x in check(buy(stop=1.05, taille=100), RULES, ctx()).violations)


def test_risk_per_trade_limit():
    # 10 000 unités * 0,0151 = 151 USD > 1 % de 10 000
    v = check(buy(stop=1.0850), RULES, ctx())
    assert any("risque" in x for x in v.violations)


def test_risk_converted_when_account_is_base_currency():
    q = Quote("USD_JPY", 149.99, 150.01, NOW)
    # 10 000 * 1.5 JPY = 15 000 JPY = 100 USD -> exactement 1 % : accepté
    assert check(buy(instrument="USD_JPY", stop=148.51), RULES, ctx(quote=q)).approved
    v = check(buy(instrument="USD_JPY", stop=148.0), RULES, ctx(quote=q))
    assert any("risque" in x for x in v.violations)


def test_unknown_conversion_refused():
    q = Quote("EUR_USD", 1.0999, 1.1001, NOW)
    v = check(buy(), RULES, ctx(quote=q, account=Account("CHF", 10_000, 10_000)))
    assert any("conversion" in x for x in v.violations)


def test_max_positions_and_one_per_instrument():
    pos = [Position(i, 1000, 1.0) for i in ("GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF")]
    assert any("positions ouvertes" in x for x in check(buy(), RULES, ctx(positions=pos)).violations)
    v = check(buy(), RULES, ctx(positions=[Position("EUR_USD", 1000, 1.1)]))
    assert any("déjà ouverte" in x for x in v.violations)


def test_daily_trade_count():
    assert any("trades aujourd'hui" in x for x in check(buy(), RULES, ctx(trades_today=6)).violations)


def test_daily_loss_limit():
    v = check(buy(), RULES, ctx(account=Account("USD", 9_800, 9_790), day_start_nav=10_000))
    assert any("perte du jour" in x for x in v.violations)


def test_trading_hours_and_days():
    assert any("hors heures" in x for x in check(buy(), RULES, ctx(now=NOW.replace(hour=22))).violations)
    saturday = NOW + timedelta(days=4)
    assert any("jour non autorisé" in x for x in check(buy(), RULES, ctx(now=saturday)).violations)


def test_news_blackout_only_for_high_impact_on_same_currency():
    ev = EconomicEvent(NOW + timedelta(minutes=20), "USD", "Non-Farm Payrolls", "High")
    assert any("blackout" in x for x in check(buy(), RULES, ctx(events=[ev])).violations)
    far = EconomicEvent(NOW + timedelta(hours=3), "USD", "NFP", "High")
    low = EconomicEvent(NOW + timedelta(minutes=5), "USD", "Discours", "Low")
    other = EconomicEvent(NOW + timedelta(minutes=5), "JPY", "BoJ", "High")
    assert check(buy(), RULES, ctx(events=[far, low, other])).approved


def test_close_requires_existing_position_but_ignores_hours():
    late = NOW.replace(hour=23)
    close = Decision(action="CLOSE", instrument="EUR_USD", raison="sortie")
    assert not check(close, RULES, ctx(now=late)).approved
    assert check(close, RULES, ctx(now=late, positions=[Position("EUR_USD", 1000, 1.1)])).approved


def test_missing_quote_refused():
    assert not check(buy(), RULES, ctx(quote=None)).approved


def test_rules_parsing_errors():
    with pytest.raises(RulesError):
        parse_rules("# pas de bloc")
    text = (ROOT / "regles.md").read_text().replace("mode: demo", "mode: live")
    with pytest.raises(RulesError):
        parse_rules(text)
    with pytest.raises(RulesError):
        parse_rules("```yaml regles\nmode: demo\n```")


# --- objectif, R:R et kill zones ---------------------------------------------------

def test_objective_required_and_side():
    assert any("objectif" in x for x in check(buy(objectif=None), RULES, ctx()).violations)
    assert any("objectif" in x for x in check(buy(objectif=1.0990), RULES, ctx()).violations)


def test_reward_risk_minimum():
    # risque = 1.1001 - 1.0950 = 0.0051 ; objectif +0.0051*1.5 -> R:R 1,5 < 2
    v = check(buy(objectif=1.1001 + 0.0051 * 1.5), RULES, ctx())
    assert any("R:R" in x for x in v.violations)
    assert check(buy(objectif=1.1001 + 0.0051 * 2.5), RULES, ctx()).approved


def test_kill_zones_in_new_york_time_winter_and_summer():
    # hiver (EST, UTC-5) : 13:00 UTC = 08:00 NY -> dans la zone ; 11:00 UTC = 06:00 NY -> hors zone
    assert check(buy(), RULES, ctx()).approved
    assert any("kill zones" in x for x in check(buy(), RULES, ctx(now=NOW.replace(hour=11))).violations)
    # été (EDT, UTC-4) : 12:00 UTC = 08:00 NY -> dans la zone
    summer = NOW.replace(month=7, day=15, hour=12)  # mercredi
    assert not any("kill zones" in x for x in check(buy(), RULES, ctx(now=summer)).violations)


def test_new_rule_keys_are_optional():
    text = (ROOT / "regles.md").read_text()
    for key in ("objectif_obligatoire", "ratio_rr_min", "kill_zones_ny"):
        text = "\n".join(l for l in text.splitlines() if not l.startswith(key))
    from tradingbot.guard import parse_rules
    r = parse_rules(text)
    assert r.ratio_rr_min == 0 and not r.objectif_obligatoire and r.kill_zones_ny == ()


# --- actions, crypto, étoiles, thèmes ------------------------------------------

STOCK_TIME = NOW.replace(hour=15)  # 10:00 à New York : séance US ouverte
LIQUID = {"tradable": True, "volume_moyen_usd": 1e9, "shortable": True}


def stock_ctx(**kw):
    base = dict(now=STOCK_TIME, quote=Quote("XOM", 99.99, 100.01, STOCK_TIME), instrument_info=LIQUID)
    base.update(kw)
    return ctx(**base)


def stock(**kw):
    # risque = 16 × (4,01 + 2 % de gap) ≈ 96 $ ; montant engagé ≈ 1 600 $ ; R:R ≈ 3,7
    d = dict(instrument="XOM", taille=16, stop=96.0, objectif=115.0, etoiles=4, theme="petrole-hausse")
    d.update(kw)
    return buy(**d)


def test_stock_buy_approved_and_risk_includes_gap():
    v = check(stock(), RULES, stock_ctx())
    assert v.approved, v.violations
    assert v.risque == pytest.approx(16 * (100.01 - 96 + 100.01 * 0.02), abs=0.01)
    assert v.theme == "petrole-hausse"


def test_stock_liquidity_price_and_tradable():
    assert any("liquidité" in x for x in check(stock(), RULES, stock_ctx(instrument_info=None)).violations)
    thin = {"tradable": True, "volume_moyen_usd": 5e6}
    assert any("volume moyen" in x for x in check(stock(), RULES, stock_ctx(instrument_info=thin)).violations)
    halted = {**LIQUID, "tradable": False}
    assert any("non négociable" in x for x in check(stock(), RULES, stock_ctx(instrument_info=halted)).violations)
    penny = Quote("XOM", 3.99, 4.01, STOCK_TIME)
    v = check(stock(stop=3.8, objectif=5.0, taille=10), RULES, stock_ctx(quote=penny))
    assert any("penny" in x for x in v.violations)


def test_stock_short_and_hours():
    short = stock(action="SELL", stop=104.0, objectif=85.0)
    assert any("découvert" in x for x in check(short, RULES, stock_ctx()).violations)
    assert any("bourse US fermée" in x for x in check(stock(), RULES, stock_ctx(market_open=False)).violations)
    early = STOCK_TIME.replace(hour=14, minute=35)  # 09:35 New York : trop près de l'ouverture
    v = check(stock(), RULES, stock_ctx(now=early, quote=Quote("XOM", 99.99, 100.01, early)))
    assert any("horaires actions" in x for x in v.violations)
    # Les kill zones forex ne s'appliquent pas aux actions : 13:00 New York est accepté.
    afternoon = STOCK_TIME.replace(hour=18)
    assert check(stock(), RULES, stock_ctx(now=afternoon, quote=Quote("XOM", 99.99, 100.01, afternoon))).approved


def test_stars_minimum_and_risk_by_stars():
    assert any("étoile" in x for x in check(stock(etoiles=3), RULES, stock_ctx()).violations)
    assert any("note" in x for x in check(stock(etoiles=None), RULES, stock_ctx()).violations)
    # 24 actions ≈ 144 $ de risque : refusé à 4 étoiles (max 100), accepté à 5 (max 150)
    assert any("risque" in x for x in check(stock(taille=24), RULES, stock_ctx()).violations)
    assert check(stock(taille=24, etoiles=5), RULES, stock_ctx()).approved


def test_theme_and_total_risk_caps():
    pos = [Position("CVX", 10, 150), Position("USO", 10, 80)]
    risks = {"CVX": {"risque": 150, "theme": "petrole-hausse"}, "USO": {"risque": 150, "theme": "petrole-hausse"}}
    v = check(stock(), RULES, stock_ctx(positions=pos, open_risks=risks))
    assert any("thème" in x for x in v.violations)
    assert check(stock(theme="defense"), RULES, stock_ctx(positions=pos, open_risks=risks)).approved
    pos3 = pos + [Position("LMT", 1, 500)]
    risks3 = {**risks, "LMT": {"risque": 150, "theme": "defense"}}
    v = check(stock(theme="autre"), RULES, stock_ctx(positions=pos3, open_risks=risks3))
    assert any("risque total" in x for x in v.violations)
    # Positions sans risque connu (ouvertes à la main) : comptées au maximum, 1,5 % chacune.
    # 3 × 150 + 96 > 500 (5 % du compte) -> refus
    manual = [Position("CVX", 1, 150), Position("USO", 1, 80), Position("LMT", 1, 500)]
    assert any("risque total" in x for x in check(stock(), RULES, stock_ctx(positions=manual)).violations)


def test_exposure_and_no_leverage():
    v = check(stock(taille=30, stop=98.5, objectif=104.0, etoiles=5), RULES, stock_ctx())
    assert any("exposition" in x for x in v.violations)  # 3 000 $ > 25 % de 10 000
    pos = [Position("SPY", 60, 150)]  # 9 000 $ déjà engagés
    v = check(stock(), RULES, stock_ctx(positions=pos, open_risks={"SPY": {"risque": 50, "theme": "indices"}}))
    assert any("levier" in x for x in v.violations)


def test_crypto_fractional_weekend_and_no_short():
    saturday = NOW.replace(day=19, hour=3)
    q = Quote("BTC_USD", 95_000, 95_010, saturday)
    btc = buy(instrument="BTC_USD", taille=0.01, stop=92_000, objectif=102_000, theme="btc")
    v = check(btc, RULES, ctx(now=saturday, quote=q))
    assert v.approved, v.violations
    short = buy(action="SELL", instrument="BTC_USD", taille=0.01, stop=98_000, objectif=88_000)
    assert any("découvert" in x for x in check(short, RULES, ctx(now=saturday, quote=q)).violations)
    v = check(buy(instrument="EUR_USD", taille=10_000.5), RULES, ctx())
    assert any("entier" in x for x in v.violations)


def test_gold_uses_forex_hours_and_metal_stop_limits():
    q = Quote("XAU_USD", 2649.5, 2650.5, NOW)
    gold = buy(instrument="XAU_USD", taille=2, stop=2610, objectif=2740, theme="or-refuge")
    assert check(gold, RULES, ctx(quote=q)).approved
    late = NOW.replace(hour=22)
    assert any("hors heures" in x for x in check(gold, RULES, ctx(now=late, quote=q)).violations)
    far = buy(instrument="XAU_USD", taille=1, stop=2550, objectif=2900)
    assert any("trop loin" in x for x in check(far, RULES, ctx(quote=q)).violations)


def test_close_allowed_on_any_held_instrument():
    close = Decision(action="CLOSE", instrument="XOM", raison="thèse invalidée")
    assert check(close, RULES, ctx(positions=[Position("XOM", 10, 100)])).approved


def test_per_class_values_need_every_class():
    text = (ROOT / "regles.md").read_text().replace(
        "distance_stop_min_pct: {forex: 0.05, metal: 0.1, crypto: 0.5, action: 0.5}",
        "distance_stop_min_pct: {forex: 0.05}")
    with pytest.raises(RulesError):
        parse_rules(text)


def test_cfd_without_volume_uses_whitelist_and_eur_account_conversion():
    cfd = {"tradable": True, "volume_moyen_usd": None}
    assert check(stock(), RULES, stock_ctx(instrument_info=cfd)).approved  # XOM est dans la liste
    q = Quote("FRO", 19.99, 20.01, STOCK_TIME)
    v = check(stock(instrument="FRO", taille=10, stop=19.0, objectif=23.0), RULES,
              stock_ctx(quote=q, instrument_info=cfd))
    assert any("inconnu (CFD)" in x for x in v.violations)
    # Compte en EUR : sans taux, risque non calculable ; avec EUR_USD = 1,10, le risque est converti.
    eur = Account("EUR", 10_000, 10_000)
    assert any("conversion" in x for x in check(stock(), RULES, stock_ctx(account=eur)).violations)
    v = check(stock(), RULES, stock_ctx(account=eur, conversion_rates={"USD": 1 / 1.10}))
    assert v.approved and v.risque == pytest.approx(16 * (100.01 - 96 + 2.0002) / 1.10, abs=0.01)
