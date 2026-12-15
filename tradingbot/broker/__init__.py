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
    else:
        raise ValueError(f"Courtier inconnu : {settings.broker!r} (paper | oanda)")
    b.assert_demo()
    return b


__all__ = ["Account", "Broker", "Candle", "LiveAccountRefused", "OrderResult", "Position", "Quote", "make_broker"]
