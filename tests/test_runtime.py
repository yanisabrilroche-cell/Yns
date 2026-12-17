"""Exécution, journal, alertes, arrêt d'urgence, cycle complet et planificateur."""
from datetime import date
from types import SimpleNamespace as NS

import httpx
import pytest

from tradingbot.bot import TradingBot
from tradingbot.executor import Executor
from tradingbot.guard import GuardVerdict
from tradingbot.journal import Journal
from tradingbot.killswitch import KillSwitch
from tradingbot.models import Decision
from tradingbot.notifier import KILL_CALLBACK, Notifier
from tradingbot.scheduler import Scheduler

from .conftest import NOW

BUY = Decision(action="BUY", instrument="EUR_USD", taille=1000, stop=1.095, objectif=1.12, etoiles=4, raison="test")


# --- exécuteur -----------------------------------------------------------------

def test_executor_paths(paper, tmp_path):
    ks = KillSwitch(tmp_path / "K")
    assert Executor(paper, ks, True).execute(Decision.hold("x"), GuardVerdict(True)) is None

    r = Executor(paper, ks, True).execute(BUY, GuardVerdict(False, ["trop gros"]))
    assert not r.ok and "trop gros" in r.message and paper.positions == {}

    r = Executor(paper, ks, False).execute(BUY, GuardVerdict(True))
    assert r.ok and r.dry_run and paper.positions == {}

    ks.activate("test")
    assert not Executor(paper, ks, True).execute(BUY, GuardVerdict(True)).ok
    ks.reset()

    r = Executor(paper, ks, True).execute(BUY, GuardVerdict(True))
    assert r.ok and not r.dry_run and paper.positions["EUR_USD"].units == 1000
    sell = Decision(action="SELL", instrument="USD_JPY", taille=500, stop=151, raison="")
    Executor(paper, ks, True).execute(sell, GuardVerdict(True))
    assert paper.positions["USD_JPY"].units == -500


# --- journal -------------------------------------------------------------------

def test_journal_counts_only_real_openings(tmp_path):
    j = Journal(tmp_path / "j.jsonl")
    j.write({"decision": {"action": "BUY"}, "execution": {"ok": True, "dry_run": False}})
    j.write({"decision": {"action": "BUY"}, "execution": {"ok": True, "dry_run": True}})
    j.write({"decision": {"action": "CLOSE"}, "execution": {"ok": True, "dry_run": False}})
    j.write({"decision": {"action": "SELL"}, "execution": {"ok": False, "dry_run": False}})
    assert j.trades_on(date.today()) == 1
    assert len(j.tail(2)) == 2 and "decision" in j.tail(1)[0]


# --- alertes et bouton d'arrêt -------------------------------------------------

class TgServer:
    def __init__(self, updates):
        self.updates = updates
        self.sent = []

    def __call__(self, req):
        method = req.url.path.rsplit("/", 1)[-1]
        self.sent.append((method, req.content))
        if method == "getUpdates":
            return httpx.Response(200, json={"ok": True, "result": self.updates})
        return httpx.Response(200, json={"ok": True})


def tg_settings(settings):
    settings.telegram_bot_token, settings.telegram_chat_id = "T", "42"
    return settings


def test_telegram_message_has_kill_button(settings):
    srv = TgServer([])
    n = Notifier(tg_settings(settings), http=httpx.Client(transport=httpx.MockTransport(srv)))
    n.send("hello")
    assert srv.sent[0][0] == "sendMessage" and KILL_CALLBACK.encode() in srv.sent[0][1]


def test_telegram_commands_only_from_authorized_chat(settings):
    srv = TgServer([
        {"update_id": 1, "callback_query": {"id": "c", "data": KILL_CALLBACK, "message": {"chat": {"id": 999}}}},
        {"update_id": 2, "message": {"chat": {"id": 999}, "text": "/stop"}},
        {"update_id": 3, "callback_query": {"id": "c2", "data": KILL_CALLBACK, "message": {"chat": {"id": 42}}}},
        {"update_id": 4, "message": {"chat": {"id": 42}, "text": "/status"}},
    ])
    n = Notifier(tg_settings(settings), http=httpx.Client(transport=httpx.MockTransport(srv)))
    assert n.poll_commands() == ["kill", "status"]
    assert n._offset == 5


def test_email_alert(settings):
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): pass
        def login(self, u, p): sent.append(("login", u))
        def send_message(self, m): sent.append(("msg", m["Subject"], m.get_content()))

    settings.smtp_host, settings.smtp_user = "smtp.test", "u"
    settings.email_from, settings.email_to = "a@test", "b@test"
    Notifier(settings, smtp_factory=FakeSMTP).send("alerte", subject="S")
    assert sent[0] == ("login", "u") and sent[1][1] == "S" and "alerte" in sent[1][2]


# --- cycle complet -------------------------------------------------------------

class FakeEngine:
    def __init__(self, decision):
        self.decision = decision
        self.calls = []

    def decide(self, rules_md, lessons_md, snapshot, journal_tail, methode_md=""):
        self.calls.append((rules_md, lessons_md, snapshot, journal_tail))
        return self.decision, {"model": "fake"}


class RecNotifier:
    def __init__(self, commands=()):
        self.msgs, self.commands = [], list(commands)

    def send(self, text, **kw):
        self.msgs.append(text)

    def poll_commands(self):
        c, self.commands = self.commands, []
        return c


def make_bot(settings, paper, decision, notifier=None):
    settings.news_feeds, settings.calendar_url = [], ""
    return TradingBot(settings, paper, FakeEngine(decision), notifier or RecNotifier())


def test_cycle_executes_valid_order_and_journals(settings, paper):
    bot = make_bot(settings, paper, BUY)
    entry = bot.run_cycle(now=NOW)
    assert entry["guard"]["approved"] and entry["execution"]["ok"]
    assert "EUR_USD" in paper.positions
    rules_md, lessons_md, snapshot, _ = bot.engine.calls[0]
    assert "```yaml regles" in rules_md and "Leçons" in lessons_md
    assert snapshot["quotes"]["EUR_USD"]["bid"] > 0
    assert bot.journal.read_all()[-1]["decision"]["action"] == "BUY"
    assert bot.notifier.msgs and "✅" in bot.notifier.msgs[0]


def test_cycle_rejects_rule_violation(settings, paper):
    bad = Decision(action="BUY", instrument="EUR_USD", taille=1_000_000, stop=None, raison="all-in")
    bot = make_bot(settings, paper, bad)
    entry = bot.run_cycle(now=NOW)
    assert not entry["guard"]["approved"] and paper.positions == {}
    assert "⛔" in bot.notifier.msgs[0]


def test_cycle_read_only_mode_sends_nothing(settings, paper):
    settings.trading_enabled = False
    bot = make_bot(settings, paper, BUY)
    entry = bot.run_cycle(now=NOW)
    assert entry["execution"]["dry_run"] and paper.positions == {}


def test_kill_switch_skips_cycle_and_flattens(settings, paper):
    paper.place_market_order("EUR_USD", 1000, 1.09)
    bot = make_bot(settings, paper, BUY, RecNotifier(["kill"]))
    bot.handle_commands()
    assert bot.kill_switch.is_active() and paper.positions == {}
    assert bot.run_cycle(now=NOW)["event"] == "cycle_skipped"
    assert bot.engine.calls == []
    bot.notifier.commands = ["resume"]
    bot.handle_commands()
    assert not bot.kill_switch.is_active()


def test_daily_trade_limit_across_cycles(settings, paper):
    bot = make_bot(settings, paper, BUY)
    for _ in range(6):
        bot.run_cycle(now=NOW)
        paper.close_position("EUR_USD")
    # trades_on() lit la date réelle des entrées ; on la cale sur NOW
    entry = bot.run_cycle(now=NOW.replace(year=date.today().year, month=date.today().month, day=date.today().day))
    assert any("trades aujourd'hui" in v for v in entry["guard"]["violations"])


# --- planificateur -------------------------------------------------------------

def test_scheduler_runs_on_interval_and_trips_kill_switch_after_errors(settings, paper):
    t = NS(now=0.0)
    bot = make_bot(settings, paper, BUY)
    runs = []
    bot.run_cycle = lambda: runs.append(t.now)

    def sleep(s):
        t.now += s

    sched = Scheduler(bot, cycle_minutes=1, poll_seconds=30, clock=lambda: t.now, sleep=sleep)
    sched.run(max_ticks=5)  # t = 0, 30, 60, 90, 120
    assert runs == [0.0, 60.0, 120.0]

    def boom():
        raise RuntimeError("panne")

    bot.run_cycle = boom
    sched2 = Scheduler(bot, cycle_minutes=0, poll_seconds=0, clock=lambda: t.now, sleep=sleep)
    sched2.run(max_ticks=3)
    assert bot.kill_switch.is_active()
    assert any("erreur" in m.lower() for m in bot.notifier.msgs)


# --- arrêts automatiques, sorties gérées, risque par position ----------------------

def test_open_position_risk_is_remembered_and_forgotten(settings, paper, prices):
    bot = make_bot(settings, paper, BUY.model_copy(update={"theme": "usd-baisse"}))
    entry = bot.run_cycle(now=NOW)
    assert entry["guard"]["risque"] > 0
    state = bot._load_state()
    assert state["ouvertes"]["EUR_USD"]["theme"] == "usd-baisse"
    assert state["ouvertes"]["EUR_USD"]["objectif"] == 1.12
    paper.close_position("EUR_USD")
    bot.engine.decision = Decision.hold("rien")
    bot.run_cycle(now=NOW)
    assert bot._load_state()["ouvertes"] == {}


def test_managed_exit_on_target(settings, paper, prices):
    bot = make_bot(settings, paper, BUY)
    bot.run_cycle(now=NOW)
    paper.targets.clear()  # simule un courtier sans ordre d'objectif (crypto chez Alpaca)
    prices["EUR_USD"] = 1.1250
    bot.engine.decision = Decision.hold("rien")
    bot.run_cycle(now=NOW)
    assert paper.positions == {}
    exits = [e for e in bot.journal.read_all() if e.get("event") == "sorties_gerees"]
    assert exits and exits[0]["sorties"][0]["motif"] == "objectif"
    assert any("🎯" in m for m in bot.notifier.msgs)


def test_circuit_breaker_daily_loss_flattens_and_stops(settings, paper, prices):
    bot = make_bot(settings, paper, Decision.hold("rien"))
    bot.run_cycle(now=NOW)  # mémorise la valeur du compte en début de journée (10 000)
    paper.balance = 9_650   # -3,5 % dans la journée
    entry = bot.run_cycle(now=NOW)
    assert entry["event"] == "cycle_skipped" and "arrêt automatique" in entry["reason"]
    assert bot.kill_switch.is_active() and "perte du jour" in bot.kill_switch.reason()
    assert len(bot.engine.calls) == 1  # Claude n'est plus appelé


def test_circuit_breaker_drawdown_from_peak(settings, paper):
    bot = make_bot(settings, paper, Decision.hold("rien"))
    paper.balance = 12_000
    bot.run_cycle(now=NOW)
    paper.balance = 10_700  # -10,8 % depuis 12 000, mais nouvelle journée
    entry = bot.run_cycle(now=NOW.replace(day=16))
    assert "plus haut" in entry["reason"] and bot.kill_switch.is_active()


def test_bot_wires_analysis_tool(settings, paper):
    eng = NS(tool_handler=None, decide=lambda *a, **k: (Decision.hold("x"), {}))
    settings.news_feeds, settings.calendar_url = [], ""
    TradingBot(settings, paper, eng, RecNotifier())
    out = eng.tool_handler("EUR_USD")
    assert out["instrument"] == "EUR_USD" and "analyse" in out and out["marche_ouvert"] is True


def test_conversion_rates_from_broker_pairs(settings, paper, prices):
    prices["EUR_USD"] = 1.10
    bot = make_bot(settings, paper, Decision.hold("x"))
    assert bot._conversion_rates("EUR", ["XOM", "BTC_USD"]) == {"USD": pytest.approx(1 / 1.10, rel=1e-3)}
    assert bot._conversion_rates("USD", ["XOM"]) == {}
