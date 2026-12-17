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
    d = dict(action="BUY", instrument="EUR_USD", taille=10_000, stop=1.0950, raison="test")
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
    v = check(buy(instrument="BTC_USD"), RULES, ctx(quote=Quote("BTC_USD", 1, 1, NOW)))
    assert not v.approved
    assert any("non autorisé" in x for x in v.violations)


def test_size_too_large():
    v = check(buy(taille=50_000, stop=1.0995), RULES, ctx())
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
    pos = [Position("GBP_USD", 1000, 1.27), Position("USD_JPY", 1000, 150)]
    assert any("positions ouvertes" in x for x in check(buy(), RULES, ctx(positions=pos)).violations)
    v = check(buy(), RULES, ctx(positions=[Position("EUR_USD", 1000, 1.1)]))
    assert any("déjà ouverte" in x for x in v.violations)


def test_daily_trade_count():
    assert any("trades aujourd'hui" in x for x in check(buy(), RULES, ctx(trades_today=5)).violations)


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
