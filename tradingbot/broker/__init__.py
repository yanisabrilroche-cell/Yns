from .base import Account, Broker, Candle, LiveAccountRefused, OrderResult, Position, Quote


def make_broker(settings) -> Broker:
    """Construit le courtier configuré et vérifie qu'il s'agit d'un compte démo."""
    if settings.broker == "paper":
        from .paper import PaperBroker
        b: Broker = PaperBroker(settings.paper_starting_balance, settings.paper_currency,
                                state_file=settings.data_dir / "paper_broker.json")
    elif settings.broker == "oanda":
        from .oanda import OandaPracticeBroker
        b = OandaPracticeBroker(settings.oanda_token, settings.oanda_account_id)
    elif settings.broker == "alpaca":
        from .alpaca import AlpacaPaperBroker
        b = AlpacaPaperBroker(settings.alpaca_key_id, settings.alpaca_secret_key)
    elif settings.broker == "ibkr":
        from .ibkr import IBKRPaperBroker
        b = IBKRPaperBroker(settings.ibkr_host, settings.ibkr_port, settings.ibkr_client_id,
                            crypto_exchange=settings.ibkr_crypto_exchange,
                            realtime_data=settings.ibkr_realtime_data)
    elif settings.broker == "mt5":
        from .mt5 import MT5DemoBroker, parse_symbol_overrides
        b = MT5DemoBroker(settings.mt5_login, settings.mt5_password, settings.mt5_server,
                          path=settings.mt5_path or None,
                          symbol_overrides=parse_symbol_overrides(settings.mt5_symbols),
                          server_offset_hours=settings.mt5_server_offset_hours)
    elif settings.broker == "mixte":
        from .alpaca import AlpacaPaperBroker
        from .oanda import OandaPracticeBroker
        from .router import RoutedBroker
        b = RoutedBroker(OandaPracticeBroker(settings.oanda_token, settings.oanda_account_id),
                         AlpacaPaperBroker(settings.alpaca_key_id, settings.alpaca_secret_key))
    else:
        raise ValueError(f"Courtier inconnu : {settings.broker!r} (paper | ibkr | oanda | alpaca | mixte | mt5)")
    b.assert_demo()
    return b


__all__ = ["Account", "Broker", "Candle", "LiveAccountRefused", "OrderResult", "Position", "Quote", "make_broker"]
