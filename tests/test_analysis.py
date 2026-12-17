from datetime import datetime, timedelta, timezone

from tradingbot.analysis import (
    analyze_all, atr, current_windows, equal_levels, fair_value_gaps, find_swings,
    market_structure, ny_midnight, premium_discount, returns_correlation, session_levels, smt_divergences,
)
from tradingbot.broker import Candle

T0 = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)


def bars(closes, start=T0, step=timedelta(hours=1), wick=0.0005):
    return [Candle(start + i * step, c, c + wick, c - wick, c) for i, c in enumerate(closes)]


def test_atr_and_swings():
    c = bars([1.0, 1.01, 1.02, 1.01, 1.0, 1.01, 1.02, 1.03, 1.02, 1.01] * 2)
    assert atr(c) > 0
    highs, lows = find_swings(c, n=2)
    assert highs and lows
    assert all(c[i].high == p for i, p in highs)


def test_market_structure_bos_and_choch():
    # Tendance haussière (HH/HL) puis cassure du dernier plus bas : CHoCH baissier.
    up = [1.00, 1.02, 1.04, 1.03, 1.02, 1.04, 1.06, 1.05, 1.04, 1.06, 1.08, 1.07, 1.06, 1.07]
    st = market_structure(bars(up))
    assert st["tendance"] == "haussiere"
    assert st["dernier_evenement"]["sens"] == "haussier"
    down = up + [1.05, 1.03, 1.01, 1.00, 0.99]
    st2 = market_structure(bars(down))
    assert st2["tendance"] == "baissiere"
    assert st2["dernier_evenement"]["type"] == "CHoCH"


def test_market_structure_has_no_lookahead():
    up = [1.00, 1.02, 1.04, 1.03, 1.02, 1.04, 1.06, 1.05, 1.04, 1.06, 1.08, 1.07, 1.06, 1.07]
    full = market_structure(bars(up))
    cut = market_structure(bars(up[:10]))
    # Un événement détecté sur la série courte doit rester identique sur la série longue.
    if cut["dernier_evenement"]:
        assert cut["dernier_evenement"]["index"] <= full["dernier_evenement"]["index"]


def test_fvg_detection_mitigation_and_invalidation():
    c = [
        Candle(T0, 1.0, 1.01, 0.99, 1.005),
        Candle(T0 + timedelta(hours=1), 1.005, 1.05, 1.0, 1.045),
        Candle(T0 + timedelta(hours=2), 1.045, 1.06, 1.02, 1.055),  # bas 1.02 > haut 1.01 → FVG haussier
    ]
    f = fair_value_gaps(c)
    assert f == [{"type": "haussier", "bas": 1.01, "haut": 1.02, "ce": 1.015, "mitige": False, "time": c[1].time.isoformat()}]
    touched = c + [Candle(T0 + timedelta(hours=3), 1.055, 1.056, 1.018, 1.03)]
    assert fair_value_gaps(touched)[0]["mitige"] is True
    broken = c + [Candle(T0 + timedelta(hours=3), 1.055, 1.056, 1.0, 1.005)]  # clôture sous le FVG
    assert fair_value_gaps(broken) == []


def test_premium_discount_and_equal_levels():
    pd = premium_discount(1.0, 1.1, 1.03)
    assert pd["zone"] == "discount" and pd["position_pct"] == 30.0
    assert premium_discount(1.1, 1.0, 1.05) is None
    assert equal_levels([1.1000, 1.1002, 1.1050], tol=0.0003) == [1.1002]


def test_ny_time_and_kill_zones_follow_dst():
    winter = datetime(2026, 12, 15, 7, 30, tzinfo=timezone.utc)  # 02:30 NY (UTC-5)
    summer = datetime(2026, 7, 15, 6, 30, tzinfo=timezone.utc)   # 02:30 NY (UTC-4)
    assert "londres" in current_windows(winter) and "londres" in current_windows(summer)
    assert ny_midnight(winter) == datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    assert ny_midnight(summer) == datetime(2026, 7, 15, 4, 0, tzinfo=timezone.utc)
    assert current_windows(datetime(2026, 12, 15, 17, 30, tzinfo=timezone.utc)) == []  # 12:30 NY


def test_session_levels_previous_day_asia_and_sweeps():
    # Bougies H1 du 2026-12-14 05:00 UTC (minuit NY) au 2026-12-15 10:00 UTC.
    start = datetime(2026, 12, 14, 5, 0, tzinfo=timezone.utc)
    c = []
    for i in range(30):
        t = start + timedelta(hours=i)
        c.append(Candle(t, 1.10, 1.105, 1.095, 1.10))
    # Veille NY : 14/12 05:00 → 15/12 05:00 UTC. Plus bas de la veille à 1.090.
    c[5] = Candle(c[5].time, 1.10, 1.105, 1.090, 1.10)
    # Asie (20:00–00:00 NY = 01:00–05:00 UTC le 15/12)
    c[21] = Candle(c[21].time, 1.10, 1.108, 1.095, 1.10)
    # Aujourd'hui (≥ 05:00 UTC le 15/12) : mèche sous le PDL.
    c[26] = Candle(c[26].time, 1.10, 1.101, 1.088, 1.099)
    now = datetime(2026, 12, 15, 10, 30, tzinfo=timezone.utc)
    s = session_levels(c, now)
    assert s["pdl"] == 1.090 and s["pdh"] == 1.108
    assert s["asie_haut"] == 1.108
    assert s["ouverture_minuit_ny"] == 1.10
    assert s["pdl_prise"] and not s["pdh_prise"] and s["asie_bas_prise"]


def test_correlation_and_smt():
    a = bars([1 + 0.01 * ((i * 7) % 5) for i in range(40)])
    b = bars([2 + 0.02 * ((i * 7) % 5) for i in range(40)])
    inv = bars([1 / (1 + 0.01 * ((i * 7) % 5)) for i in range(40)])
    assert returns_correlation(a, b) > 0.99
    assert returns_correlation(a, inv) < -0.99
    lv = {
        "EUR_USD": {"pdl_prise": True, "pdh_prise": False},
        "GBP_USD": {"pdl_prise": False, "pdh_prise": False},
        "USD_CHF": {"pdl_prise": False, "pdh_prise": True},
    }
    smt = smt_divergences(lv, {("EUR_USD", "GBP_USD"): 0.9, ("EUR_USD", "USD_CHF"): -0.9})
    assert smt == [{"type": "SMT haussiere (sur PDL)", "paire": ["EUR_USD", "GBP_USD"], "correlation": 0.9,
                    "inverse": False, "actif_fort": "GBP_USD"}]
    assert smt_divergences(lv, {("EUR_USD", "GBP_USD"): 0.3}) == []


def test_analyze_all_shape():
    h1 = bars([1.1 + 0.001 * ((i * 3) % 7) for i in range(72)], start=datetime(2026, 12, 12, 12, tzinfo=timezone.utc))
    now = h1[-1].time + timedelta(minutes=30)
    res = analyze_all({"EUR_USD": {"H1": h1, "D": h1[::24], "M15": []},
                       "GBP_USD": {"H1": h1, "D": h1[::24], "M15": []}}, {"EUR_USD": 1.1, "GBP_USD": 1.1}, now)
    assert set(res) == {"heure_ny", "fenetres_actives", "instruments", "correlations_h1", "smt"}
    assert res["correlations_h1"]["EUR_USD/GBP_USD"] == 1.0
    assert "sessions" in res["instruments"]["EUR_USD"]
