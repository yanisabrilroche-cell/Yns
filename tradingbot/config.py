"""Chargement de la configuration depuis .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "oui", "on"}


def _list(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


@dataclass
class Settings:
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    claude_effort: str = "high"

    broker: str = "paper"
    oanda_token: str = ""
    oanda_account_id: str = ""
    alpaca_key_id: str = ""
    alpaca_secret_key: str = ""
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 4002
    ibkr_client_id: int = 17
    ibkr_crypto_exchange: str = "PAXOS"
    ibkr_realtime_data: bool = False
    mt5_login: str = ""
    mt5_password: str = ""
    mt5_server: str = ""
    mt5_path: str = ""
    mt5_symbols: str = ""
    mt5_server_offset_hours: float | None = None
    paper_starting_balance: float = 10_000.0
    paper_currency: str = "USD"
    trading_enabled: bool = False

    instruments: list[str] = field(default_factory=lambda: ["EUR_USD"])
    news_feeds: list[str] = field(default_factory=list)
    calendar_url: str = ""

    cycle_minutes: int = 15

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = ""

    data_dir: Path = Path("data")
    rules_file: Path = Path("regles.md")
    lessons_file: Path = Path("lecons.md")
    methode_file: Path = Path("methode.md")

    @property
    def journal_file(self) -> Path:
        return self.data_dir / "journal.jsonl"

    @property
    def kill_switch_file(self) -> Path:
        return self.data_dir / "KILL_SWITCH"

    @property
    def state_file(self) -> Path:
        return self.data_dir / "state.json"


def load_settings(env_file: str | None = ".env") -> Settings:
    if env_file:
        load_dotenv(env_file, override=False)
    e = os.environ.get
    s = Settings(
        anthropic_api_key=e("ANTHROPIC_API_KEY", ""),
        claude_model=e("CLAUDE_MODEL") or "claude-opus-5-5",
        claude_effort=e("CLAUDE_EFFORT") or "high",
        broker=(e("BROKER") or "paper").lower(),
        oanda_token=e("OANDA_PRACTICE_TOKEN", ""),
        oanda_account_id=e("OANDA_PRACTICE_ACCOUNT_ID", ""),
        alpaca_key_id=e("ALPACA_PAPER_KEY_ID", ""),
        alpaca_secret_key=e("ALPACA_PAPER_SECRET_KEY", ""),
        ibkr_host=e("IBKR_HOTE") or "127.0.0.1",
        ibkr_port=int(e("IBKR_PORT") or 4002),
        ibkr_client_id=int(e("IBKR_CLIENT_ID") or 17),
        ibkr_crypto_exchange=e("IBKR_BOURSE_CRYPTO") or "PAXOS",
        ibkr_realtime_data=_bool(e("IBKR_DONNEES_TEMPS_REEL"), False),
        mt5_login=e("MT5_LOGIN", ""),
        mt5_password=e("MT5_PASSWORD", ""),
        mt5_server=e("MT5_SERVER", ""),
        mt5_path=e("MT5_PATH", ""),
        mt5_symbols=e("MT5_SYMBOLES", ""),
        mt5_server_offset_hours=float(e("MT5_DECALAGE_SERVEUR_HEURES")) if e("MT5_DECALAGE_SERVEUR_HEURES") else None,
        paper_starting_balance=float(e("PAPER_STARTING_BALANCE") or 10_000),
        paper_currency=e("PAPER_CURRENCY") or "USD",
        trading_enabled=_bool(e("TRADING_ENABLED"), False),
        instruments=_list(e("INSTRUMENTS")) or ["EUR_USD"],
        news_feeds=_list(e("NEWS_FEEDS")),
        calendar_url=e("CALENDAR_URL", ""),
        cycle_minutes=int(e("CYCLE_MINUTES") or 15),
        telegram_bot_token=e("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=e("TELEGRAM_CHAT_ID", ""),
        smtp_host=e("SMTP_HOST", ""),
        smtp_port=int(e("SMTP_PORT") or 587),
        smtp_user=e("SMTP_USER", ""),
        smtp_password=e("SMTP_PASSWORD", ""),
        email_from=e("ALERT_EMAIL_FROM", ""),
        email_to=e("ALERT_EMAIL_TO", ""),
        data_dir=Path(e("DATA_DIR") or "data"),
        rules_file=Path(e("RULES_FILE") or "regles.md"),
        lessons_file=Path(e("LESSONS_FILE") or "lecons.md"),
        methode_file=Path(e("METHODE_FILE") or "methode.md"),
    )
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
