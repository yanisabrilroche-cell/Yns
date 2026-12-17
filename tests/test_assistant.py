from pathlib import Path

from tradingbot.assistant import configure, read_env_value, set_trading, update_env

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
    v = configure(ask=answers("", "n"), ask_secret=answers("sk-ant-test"), env=env,
                  example=ROOT / ".env.example", out=lambda s: None)
    text = env.read_text()
    assert read_env_value(text, "BROKER") == "mt5" and read_env_value(text, "MT5_LOGIN") == ""
    assert read_env_value(text, "ANTHROPIC_API_KEY") == "sk-ant-test"
    assert read_env_value(text, "TRADING_ENABLED") == "false"
    assert "TELEGRAM_BOT_TOKEN" not in v


def test_configure_with_credentials_and_keeps_existing_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text((ROOT / ".env.example").read_text().replace("ANTHROPIC_API_KEY=", "ANTHROPIC_API_KEY=old"))
    configure(ask=answers("n", "12345", "Courtier-Demo", "o", "777"), ask_secret=answers("pw", "", "tok"),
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
