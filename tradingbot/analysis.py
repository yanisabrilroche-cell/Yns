"""Analyse technique déterministe : structure ICT, liquidité, FVG, sessions, SMT.

Ces calculs donnent à Claude des faits objectifs (et reproductibles) au lieu
de lui faire tout déduire des bougies brutes. Définitions : voir les skills
du plugin `trading-ict-fondamentale` (ict-market-structure, ict-liquidity,
ict-pd-arrays, ict-time-sessions, smt-divergence).

Toutes les fonctions sont pures : elles ne lisent que les bougies fournies.
Les heures ICT sont en heure de New York ; les bougies sont en UTC.
"""
from __future__ import annotations

import math
from datetime import datetime, time, timedelta
from itertools import combinations
from zoneinfo import ZoneInfo

from .broker import Candle

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

# Kill zones et fenêtres Silver Bullet, en heure de New York (début, fin).
KILL_ZONES_NY = {
    "asie": (time(20), time(23, 59, 59)),
    "londres": (time(2), time(5)),
    "new_york": (time(7), time(10)),
    "london_close": (time(10), time(12)),
}
SILVER_BULLETS_NY = {
    "silver_bullet_londres": (time(3), time(4)),
    "silver_bullet_am": (time(10), time(11)),
    "silver_bullet_pm": (time(14), time(15)),
}


# --- outils de base -----------------------------------------------------------

def atr(c: list[Candle], n: int = 14) -> float | None:
    if len(c) < n + 1:
        return None
    trs = [max(c[i].high - c[i].low, abs(c[i].high - c[i - 1].close), abs(c[i].low - c[i - 1].close))
           for i in range(len(c) - n, len(c))]
    return sum(trs) / n


def find_swings(c: list[Candle], n: int = 2) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Swings confirmés (n bougies de chaque côté). Renvoie (hauts, bas) : listes (index, prix)."""
    highs, lows = [], []
    for i in range(n, len(c) - n):
        if all(c[i].high > c[i - k].high and c[i].high > c[i + k].high for k in range(1, n + 1)):
            highs.append((i, c[i].high))
        if all(c[i].low < c[i - k].low and c[i].low < c[i + k].low for k in range(1, n + 1)):
            lows.append((i, c[i].low))
    return highs, lows


def market_structure(c: list[Candle], n: int = 2) -> dict:
    """Tendance et dernier événement de structure (BOS / CHoCH) sur clôture.

    Un swing n'est utilisable qu'une fois confirmé, soit n bougies après lui :
    aucun regard vers le futur.
    """
    highs, lows = find_swings(c, n)
    trend = None  # "haussiere" | "baissiere"
    last_event = None
    hi_i = lo_i = 0
    last_high = last_low = None
    broken_high = broken_low = None
    for i in range(len(c)):
        while hi_i < len(highs) and highs[hi_i][0] + n <= i:
            last_high = highs[hi_i]
            hi_i += 1
        while lo_i < len(lows) and lows[lo_i][0] + n <= i:
            last_low = lows[lo_i]
            lo_i += 1
        if last_high and last_high != broken_high and c[i].close > last_high[1]:
            kind = "BOS" if trend == "haussiere" else "CHoCH"
            trend, broken_high = "haussiere", last_high
            last_event = {"type": kind, "sens": "haussier", "niveau": last_high[1],
                          "time": c[i].time.isoformat(), "index": i}
        if last_low and last_low != broken_low and c[i].close < last_low[1]:
            kind = "BOS" if trend == "baissiere" else "CHoCH"
            trend, broken_low = "baissiere", last_low
            last_event = {"type": kind, "sens": "baissier", "niveau": last_low[1],
                          "time": c[i].time.isoformat(), "index": i}
    return {
        "tendance": trend or "indeterminee",
        "dernier_evenement": last_event,
        "dernier_swing_haut": last_high[1] if last_high else None,
        "dernier_swing_bas": last_low[1] if last_low else None,
        "swings_hauts": [p for _, p in highs[-4:]],
        "swings_bas": [p for _, p in lows[-4:]],
    }


def premium_discount(low: float, high: float, price: float) -> dict | None:
    if high is None or low is None or high <= low:
        return None
    pct = (price - low) / (high - low)
    return {"bas": low, "haut": high, "equilibre": (low + high) / 2,
            "position_pct": round(pct * 100, 1), "zone": "premium" if pct > 0.5 else "discount"}


def fair_value_gaps(c: list[Candle], min_size: float = 0.0, keep: int = 5) -> list[dict]:
    """FVG encore valides (non invalidés par une clôture au-delà du bord opposé)."""
    out = []
    for k in range(1, len(c) - 1):
        a, b, d = c[k - 1], c[k], c[k + 1]
        fvg = None
        if d.low > a.high and d.low - a.high >= min_size:
            fvg = {"type": "haussier", "bas": a.high, "haut": d.low}
        elif d.high < a.low and a.low - d.high >= min_size:
            fvg = {"type": "baissier", "bas": d.high, "haut": a.low}
        if not fvg:
            continue
        later = c[k + 2:]
        if fvg["type"] == "haussier":
            if any(x.close < fvg["bas"] for x in later):
                continue
            touched = any(x.low <= fvg["haut"] for x in later)
        else:
            if any(x.close > fvg["haut"] for x in later):
                continue
            touched = any(x.high >= fvg["bas"] for x in later)
        fvg.update({"ce": round((fvg["bas"] + fvg["haut"]) / 2, 6), "mitige": touched, "time": b.time.isoformat()})
        out.append(fvg)
    return out[-keep:]


def equal_levels(levels: list[float], tol: float) -> list[float]:
    """Niveaux « relativement égaux » (equal highs / lows) : au moins deux swings à ±tol."""
    out = []
    for i, a in enumerate(levels):
        for b in levels[i + 1:]:
            if abs(a - b) <= tol:
                out.append(round(max(a, b), 6))
    return sorted(set(out))


# --- temps et sessions --------------------------------------------------------

def ny_midnight(now: datetime) -> datetime:
    """Minuit (heure de New York) du jour new-yorkais de `now`, en UTC."""
    d = now.astimezone(NY).date()
    return datetime.combine(d, time(0), NY).astimezone(UTC)


def current_windows(now: datetime) -> list[str]:
    t = now.astimezone(NY).time()
    return [name for name, (a, b) in {**KILL_ZONES_NY, **SILVER_BULLETS_NY}.items() if a <= t < b]


def session_levels(c: list[Candle], now: datetime) -> dict:
    """PDH/PDL, range asiatique, ouverture de minuit NY, extrêmes du jour (jours new-yorkais)."""
    today = ny_midnight(now)
    ny_date = now.astimezone(NY).date()
    prev = datetime.combine(ny_date - timedelta(days=1), time(0), NY).astimezone(UTC)
    asia_start = datetime.combine(ny_date - timedelta(days=1), time(20), NY).astimezone(UTC)

    prev_c = [x for x in c if prev <= x.time < today]
    asia_c = [x for x in c if asia_start <= x.time < today]
    today_c = [x for x in c if today <= x.time <= now]

    def hl(xs):
        return (max(x.high for x in xs), min(x.low for x in xs)) if xs else (None, None)

    pdh, pdl = hl(prev_c)
    ah, al = hl(asia_c)
    th, tl = hl(today_c)
    return {
        "pdh": pdh, "pdl": pdl,
        "asie_haut": ah, "asie_bas": al,
        "ouverture_minuit_ny": today_c[0].open if today_c else None,
        "haut_du_jour": th, "bas_du_jour": tl,
        "pdh_prise": bool(th and pdh and th > pdh),
        "pdl_prise": bool(tl and pdl and tl < pdl),
        "asie_haut_prise": bool(th and ah and th > ah),
        "asie_bas_prise": bool(tl and al and tl < al),
    }


# --- SMT ----------------------------------------------------------------------

def returns_correlation(a: list[Candle], b: list[Candle]) -> float | None:
    """Corrélation des rendements log de deux séries, alignées par horodatage."""
    ca = {x.time: x.close for x in a}
    common = [x.time for x in b if x.time in ca]
    if len(common) < 20:
        return None
    cb = {x.time: x.close for x in b}
    ra = [math.log(ca[common[i]] / ca[common[i - 1]]) for i in range(1, len(common))]
    rb = [math.log(cb[common[i]] / cb[common[i - 1]]) for i in range(1, len(common))]
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else None


def smt_divergences(levels: dict[str, dict], correlations: dict[tuple[str, str], float],
                    min_corr: float = 0.7) -> list[dict]:
    """Divergences SMT sur les plus hauts / bas de la veille entre paires corrélées."""
    out = []
    for (a, b), corr in correlations.items():
        if corr is None or abs(corr) < min_corr or a not in levels or b not in levels:
            continue
        la, lb = levels[a], levels[b]
        inverse = corr < 0
        # Pour une paire inverse, un plus bas de A correspond à un plus haut de B.
        b_low_taken = lb["pdh_prise"] if inverse else lb["pdl_prise"]
        b_high_taken = lb["pdl_prise"] if inverse else lb["pdh_prise"]
        if la["pdl_prise"] != b_low_taken:
            fort = b if la["pdl_prise"] else a
            out.append({"type": "SMT haussiere (sur PDL)", "paire": [a, b], "correlation": round(corr, 2),
                        "inverse": inverse, "actif_fort": fort})
        if la["pdh_prise"] != b_high_taken:
            faible = b if la["pdh_prise"] else a
            out.append({"type": "SMT baissiere (sur PDH)", "paire": [a, b], "correlation": round(corr, 2),
                        "inverse": inverse, "actif_faible": faible})
    return out


# --- synthèse -----------------------------------------------------------------

def analyze_instrument(candles: dict[str, list[Candle]], price: float, now: datetime) -> dict:
    d1, h1, m15 = candles.get("D", []), candles.get("H1", []), candles.get("M15", [])
    a_h1 = atr(h1) or 0.0
    st_d1 = market_structure(d1) if d1 else None
    st_h1 = market_structure(h1) if h1 else None
    st_m15 = market_structure(m15) if m15 else None
    dr = premium_discount(st_h1["dernier_swing_bas"], st_h1["dernier_swing_haut"], price) if st_h1 else None
    sess = session_levels(h1 or m15, now)
    hi, lo = find_swings(h1)
    tol = 0.1 * a_h1 if a_h1 else 0.0
    return _round_floats({
        "prix": price,
        "atr_h1": round(a_h1, 6) if a_h1 else None,
        "structure_d1": st_d1,
        "structure_h1": st_h1,
        "structure_m15": st_m15,
        "dealing_range_h1": dr,
        "sessions": sess,
        "equal_highs_h1": equal_levels([p for _, p in hi[-8:]], tol) if tol else [],
        "equal_lows_h1": equal_levels([p for _, p in lo[-8:]], tol) if tol else [],
        "fvg_h1": fair_value_gaps(h1, min_size=0.1 * a_h1),
        "fvg_m15": fair_value_gaps(m15, min_size=0.05 * a_h1),
    })


def _round_floats(x, nd: int = 6):
    """Arrondit les prix (évite 1.0823108849999998 dans le prompt)."""
    if isinstance(x, float):
        return round(x, nd)
    if isinstance(x, dict):
        return {k: _round_floats(v, nd) for k, v in x.items()}
    if isinstance(x, list):
        return [_round_floats(v, nd) for v in x]
    return x


def analyze_all(candles_by_inst: dict[str, dict[str, list[Candle]]], prices: dict[str, float],
                now: datetime) -> dict:
    per = {inst: analyze_instrument(cs, prices[inst], now)
           for inst, cs in candles_by_inst.items() if inst in prices}
    corr = {(a, b): returns_correlation(candles_by_inst[a].get("H1", []), candles_by_inst[b].get("H1", []))
            for a, b in combinations(sorted(per), 2)}
    return {
        "heure_ny": now.astimezone(NY).strftime("%Y-%m-%d %H:%M"),
        "fenetres_actives": current_windows(now),
        "instruments": per,
        "correlations_h1": {f"{a}/{b}": (round(v, 2) if v is not None else None) for (a, b), v in corr.items()},
        "smt": smt_divergences({k: v["sessions"] for k, v in per.items()}, corr),
    }
