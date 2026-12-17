"""Collecte de données : prix, news (RSS), calendrier économique.

Chaque source échoue « en douceur » : une source indisponible renvoie une
liste vide et une note d'erreur, jamais une exception qui bloquerait le cycle.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from .analysis import analyze_all
from .broker import Broker

CURRENCY_OF_COUNTRY = {  # le calendrier ForexFactory utilise le code devise dans "country"
    "USD": "USD", "EUR": "EUR", "GBP": "GBP", "JPY": "JPY", "AUD": "AUD",
    "CAD": "CAD", "CHF": "CHF", "NZD": "NZD", "CNY": "CNY",
}


@dataclass
class EconomicEvent:
    time: datetime
    currency: str
    title: str
    impact: str  # High | Medium | Low | Holiday
    forecast: str = ""
    previous: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["time"] = self.time.isoformat()
        return d


@dataclass
class NewsItem:
    title: str
    source: str
    published: datetime | None
    link: str = ""

    def to_dict(self) -> dict:
        return {"title": self.title, "source": self.source, "link": self.link,
                "published": self.published.isoformat() if self.published else None}


@dataclass
class MarketSnapshot:
    time: datetime
    account: dict
    positions: list[dict]
    quotes: dict[str, dict]
    candles: dict[str, list[dict]]
    analysis: dict = field(default_factory=dict)
    news: list[dict] = field(default_factory=list)
    calendar: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["time"] = self.time.isoformat()
        return d


def fetch_news(feeds: list[str], client: httpx.Client, limit_per_feed: int = 10) -> tuple[list[NewsItem], list[str]]:
    items, errors = [], []
    for url in feeds:
        try:
            r = client.get(url, follow_redirects=True)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
            for it in entries[:limit_per_feed]:
                title = (it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
                link = it.findtext("link") or ""
                pub_raw = it.findtext("pubDate") or it.findtext("{http://www.w3.org/2005/Atom}updated")
                pub = None
                if pub_raw:
                    try:
                        pub = parsedate_to_datetime(pub_raw)
                    except (TypeError, ValueError):
                        try:
                            pub = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                        except ValueError:
                            pub = None
                if title:
                    items.append(NewsItem(title, httpx.URL(url).host, pub, link.strip()))
        except Exception as exc:  # source externe : on n'interrompt pas le cycle
            errors.append(f"news {url}: {exc}")
    items.sort(key=lambda n: n.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items, errors


def parse_calendar(raw: list[dict]) -> list[EconomicEvent]:
    out = []
    for ev in raw:
        try:
            t = datetime.fromisoformat(ev["date"]).astimezone(timezone.utc)
        except (KeyError, ValueError):
            continue
        out.append(EconomicEvent(
            time=t,
            currency=CURRENCY_OF_COUNTRY.get(ev.get("country", ""), ev.get("country", "")),
            title=ev.get("title", ""),
            impact=ev.get("impact", ""),
            forecast=ev.get("forecast", "") or "",
            previous=ev.get("previous", "") or "",
        ))
    return sorted(out, key=lambda e: e.time)


def fetch_calendar(url: str, client: httpx.Client) -> tuple[list[EconomicEvent], list[str]]:
    if not url:
        return [], []
    try:
        r = client.get(url, follow_redirects=True)
        r.raise_for_status()
        return parse_calendar(r.json()), []
    except Exception as exc:
        return [], [f"calendrier {url}: {exc}"]


# Unités de temps récupérées : D1 pour le biais, H1 pour la structure et les sessions, M15 pour l'entrée.
CANDLE_PLAN = {"D": 30, "H1": 96, "M15": 96}


def collect_snapshot(
    broker: Broker,
    instruments: list[str],
    news_feeds: list[str],
    calendar_url: str,
    http: httpx.Client | None = None,
    now: datetime | None = None,
) -> tuple[MarketSnapshot, list[EconomicEvent]]:
    """Renvoie l'instantané (pour Claude et le journal) et les événements typés (pour le garde-fou)."""
    now = now or datetime.now(timezone.utc)
    http = http or httpx.Client(timeout=15, headers={"User-Agent": "demo-trading-bot/1.0"})
    errors: list[str] = []

    acct = broker.get_account()
    positions = [vars(p) for p in broker.get_positions()]
    quotes, candles, raw, mids = {}, {}, {}, {}
    for inst in instruments:
        try:
            q = broker.get_quote(inst)
            quotes[inst] = {"bid": q.bid, "ask": q.ask, "mid": round(q.mid, 6), "time": q.time.isoformat()}
            mids[inst] = q.mid
            raw[inst] = {g: broker.get_candles(inst, g, n) for g, n in CANDLE_PLAN.items()}
            # Seules les 24 dernières bougies H1 partent telles quelles vers Claude ;
            # le reste est résumé par l'analyse ICT/SMT ci-dessous (moins de tokens).
            candles[inst] = [
                {"t": c.time.isoformat(), "o": c.open, "h": c.high, "l": c.low, "c": c.close}
                for c in raw[inst]["H1"][-24:]
            ]
        except Exception as exc:
            errors.append(f"prix {inst}: {exc}")
    try:
        analysis = analyze_all(raw, mids, now)
    except Exception as exc:
        analysis = {}
        errors.append(f"analyse: {exc}")

    news, errs = fetch_news(news_feeds, http)
    errors += errs
    events, errs = fetch_calendar(calendar_url, http)
    errors += errs
    upcoming = [e for e in events if e.time >= now][:30]

    snap = MarketSnapshot(
        time=now, account=vars(acct), positions=positions, quotes=quotes, candles=candles, analysis=analysis,
        news=[n.to_dict() for n in news[:25]], calendar=[e.to_dict() for e in upcoming], errors=errors,
    )
    return snap, events


def analyze_symbol(broker: Broker, instrument: str, now: datetime | None = None) -> dict:
    """Analyse complète d'un instrument à la demande (outil analyser_instrument de Claude).

    Renvoie prix, analyse ICT multi-unités de temps, 10 dernières bougies
    journalières, ouverture du marché et liquidité (actions). Ne lève jamais :
    une erreur est renvoyée dans {"erreur": ...}.
    """
    from .analysis import analyze_instrument  # import local : évite un cycle d'import
    from .instruments import asset_class

    now = now or datetime.now(timezone.utc)
    inst = instrument.strip().upper().replace("/", "_")
    try:
        q = broker.get_quote(inst)
        candles = {g: broker.get_candles(inst, g, n) for g, n in CANDLE_PLAN.items()}
        if not candles["D"] and not candles["H1"]:
            return {"instrument": inst, "erreur": "aucune donnée de prix (ticker inconnu ?)"}
        out = {
            "instrument": inst,
            "classe": asset_class(inst),
            "bid": q.bid, "ask": q.ask, "heure_prix": q.time.isoformat(),
            "marche_ouvert": broker.is_market_open(inst, now),
            "analyse": analyze_instrument(candles, q.mid, now),
            "bougies_d1": [
                {"t": c.time.date().isoformat(), "o": c.open, "h": c.high, "l": c.low, "c": c.close, "v": c.volume}
                for c in candles["D"][-10:]
            ],
        }
        if out["classe"] == "action":
            out["liquidite"] = broker.get_instrument_info(inst)
        if len(candles["D"]) >= 2:
            first, last = candles["D"][0].close, candles["D"][-1].close
            out["variation_30j_pct"] = round((last - first) / first * 100, 2)
            out["variation_veille_pct"] = round((last - candles["D"][-2].close) / candles["D"][-2].close * 100, 2)
        return out
    except Exception as exc:
        return {"instrument": inst, "erreur": str(exc)[:300]}
