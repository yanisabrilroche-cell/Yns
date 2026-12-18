from pathlib import Path

from tradingbot.assistant import configure, detect_ibkr, read_env_value, set_trading, update_env

ROOT = Path(__file__).resolve().parent.parent


def answers(*items):
    it = iter(items)
    return lambda prompt="": next(it)


def test_update_env_replaces_and_appends():
    text = "A=1\n# commentaire\nB=\n"
    out = update_env(text, {"B": "x\\y", "C": "3"})
    assert out == "A=1\n# commentaire\nB=x\\y\nC=3\n"
    assert read_env_value(out, "B") == "x\\y" and read_env_value(out, "Z") == ""


def test_configure_with_open_mt5_terminal(tmp_path):
    env = tmp_path / ".env"
    v = configure(ask=answers("2", "", "n"), ask_secret=answers("sk-ant-test"), env=env,
                  example=ROOT / ".env.example", out=lambda s: None)
    text = env.read_text()
    assert read_env_value(text, "BROKER") == "mt5" and read_env_value(text, "MT5_LOGIN") == ""
    assert read_env_value(text, "ANTHROPIC_API_KEY") == "sk-ant-test"
    assert read_env_value(text, "TRADING_ENABLED") == "false"
    assert "TELEGRAM_BOT_TOKEN" not in v


def test_configure_with_credentials_and_keeps_existing_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text((ROOT / ".env.example").read_text().replace("ANTHROPIC_API_KEY=", "ANTHROPIC_API_KEY=old"))
    configure(ask=answers("2", "n", "12345", "Courtier-Demo", "o", "777"), ask_secret=answers("pw", "", "tok"),
              env=env, example=ROOT / ".env.example", out=lambda s: None)
    text = env.read_text()
    assert read_env_value(text, "MT5_LOGIN") == "12345" and read_env_value(text, "MT5_PASSWORD") == "pw"
    assert read_env_value(text, "MT5_SERVER") == "Courtier-Demo"
    assert read_env_value(text, "ANTHROPIC_API_KEY") == "old"
    assert read_env_value(text, "TELEGRAM_BOT_TOKEN") == "tok" and read_env_value(text, "TELEGRAM_CHAT_ID") == "777"


def test_set_trading_requires_confirmation(tmp_path):
    env = tmp_path / ".env"
    env.write_text("TRADING_ENABLED=false\n")
    assert not set_trading(True, env=env, ask=answers("n"), out=lambda s: None)
    assert read_env_value(env.read_text(), "TRADING_ENABLED") == "false"
    assert set_trading(True, env=env, ask=answers("o"), out=lambda s: None)
    assert read_env_value(env.read_text(), "TRADING_ENABLED") == "true"
    assert set_trading(False, env=env, out=lambda s: None)
    assert read_env_value(env.read_text(), "TRADING_ENABLED") == "false"


def test_detect_ibkr_prefers_paper_and_flags_live():
    assert detect_ibkr(probe=lambda h, p: p in (4002, 4001)) == (4002, "paper")
    assert detect_ibkr(probe=lambda h, p: p == 7497) == (7497, "paper")
    assert detect_ibkr(probe=lambda h, p: p == 4001) == (None, "reel")
    assert detect_ibkr(probe=lambda h, p: False) == (None, "absent")


def test_configure_ibkr_waits_for_gateway(tmp_path):
    env = tmp_path / ".env"
    opened = iter([False, True])  # IB Gateway absent au 1er essai, ouvert au 2e
    state = {"open": False}

    def probe(host, port):
        return state["open"] and port == 4002

    def ask(prompt=""):
        if "Entrée une fois" in prompt:
            state["open"] = next(opened) or True
            return ""
        return {"Votre choix": "", "Configurer Telegram": "n"}.get(
            next((k for k in ("Votre choix", "Configurer Telegram") if k in prompt), ""), "")

    out = []
    configure(ask=ask, ask_secret=answers("sk-ant-x"), env=env, example=ROOT / ".env.example",
              out=out.append, probe=probe)
    text = env.read_text()
    assert read_env_value(text, "BROKER") == "ibkr" and read_env_value(text, "IBKR_PORT") == "4002"
    assert any("Paper Trading" in line for line in out) and any("détecté" in line for line in out)
