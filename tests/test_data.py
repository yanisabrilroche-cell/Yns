from datetime import timedelta

import httpx

from tradingbot.data import collect_snapshot, fetch_news, parse_calendar

from .conftest import NOW

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Old</title><link>a</link><pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate></item>
<item><title>Fed hawkish</title><link>b</link><pubDate>Tue, 15 Dec 2026 09:00:00 GMT</pubDate></item>
</channel></rss>"""

CAL = [
    {"title": "CPI m/m", "country": "USD", "date": "2026-12-15T08:30:00-05:00", "impact": "High",
     "forecast": "0.3%", "previous": "0.2%"},
    {"title": "Bad", "country": "EUR"},
]


def handler(req):
    if "rss" in req.url.path:
        return httpx.Response(200, content=RSS)
    if "cal" in req.url.path:
        return httpx.Response(200, json=CAL)
    return httpx.Response(500)


def test_news_sorted_and_errors_soft():
    client = httpx.Client(transport=httpx.MockTransport(handler))
    items, errors = fetch_news(["https://x.test/rss", "https://x.test/down"], client)
    assert [i.title for i in items] == ["Fed hawkish", "Old"]
    assert len(errors) == 1


def test_calendar_parsed_to_utc():
    ev = parse_calendar(CAL)
    assert len(ev) == 1
    assert ev[0].time.hour == 13 and ev[0].currency == "USD" and ev[0].impact == "High"


def test_collect_snapshot(paper):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    snap, events = collect_snapshot(paper, ["EUR_USD"], ["https://x.test/rss"], "https://x.test/cal",
                                    http=client, now=NOW)
    d = snap.to_dict()
    assert d["quotes"]["EUR_USD"]["bid"] > 0
    assert len(d["candles"]["EUR_USD"]) == 24
    assert "EUR_USD" in d["analysis"]["instruments"]
    assert d["news"][0]["title"] == "Fed hawkish"
    assert d["calendar"][0]["title"] == "CPI m/m"
    assert events[0].time - NOW == timedelta(minutes=30)
