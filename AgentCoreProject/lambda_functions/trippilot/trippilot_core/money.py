"""Deterministic money handling: Decimal arithmetic, half-up rounding to cents, indicative FX."""
from decimal import ROUND_HALF_UP, Decimal

# Indicative USD value of one unit of each currency, for the workshop only (not live rates).
USD_PER = {"USD": "1.0", "AED": "0.2723", "SAR": "0.2667", "QAR": "0.2747", "GBP": "1.27", "EUR": "1.08",
           "SGD": "0.74", "INR": "0.012", "EGP": "0.0205", "TRY": "0.031"}
USD_PER = {k: Decimal(v) for k, v in USD_PER.items()}
CENT = Decimal("0.01")
FX_NOTE = "Converted amounts use fixed indicative workshop rates, not live market rates."


class UnsupportedCurrency(ValueError):
    pass


def D(value) -> Decimal:
    """Any number (int, float, str, Decimal) as a Decimal, without float artefacts."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def r2(value) -> Decimal:
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _rate(currency: str) -> Decimal:
    code = str(currency).upper()
    if code not in USD_PER:
        raise UnsupportedCurrency(f"unsupported currency {code}; supported: {', '.join(sorted(USD_PER))}")
    return USD_PER[code]


def convert(amount, from_currency: str, to_currency: str) -> Decimal:
    """Convert and round to cents. Same-currency amounts are only rounded."""
    if str(from_currency).upper() == str(to_currency).upper():
        return r2(amount)
    return r2(D(amount) * _rate(from_currency) / _rate(to_currency))


def money(amount, currency: str) -> dict:
    return {"amount": float(r2(amount)), "currency": str(currency).upper()}


def num(value) -> float:
    return float(r2(value))
