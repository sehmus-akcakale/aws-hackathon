"""Indicative currency conversion and totals.

The rates and the rounding match handler.py exactly, so a hold made by the Lambda and a quote from these
functions agree to the cent (the TRV-01 London scenario is USD 1,562.60).
"""

# Indicative USD value of one unit of each currency, for the workshop only (not live rates).
USD_PER = {"USD": 1.0, "AED": 0.2723, "SAR": 0.2667, "QAR": 0.2747, "GBP": 1.27, "EUR": 1.08,
           "SGD": 0.74, "INR": 0.012, "EGP": 0.0205, "TRY": 0.031}

RATES_NOTE = "Converted amounts use indicative workshop rates, not live market rates."


def supported(currency):
    return str(currency).upper() in USD_PER


def to_usd(amount, currency):
    return float(amount) * USD_PER.get(str(currency).upper(), 1.0)


def convert(amount, from_currency, to_currency):
    """Same as handler._to: convert through USD and round to 2 decimals."""
    return round(to_usd(amount, from_currency) / USD_PER.get(str(to_currency).upper(), 1.0), 2)


def stay_total(nightly_rate, nights):
    return round(float(nightly_rate) * int(nights), 2)


def hotel_cost(nightly_rate, currency, nights, to_currency):
    """(nightly, total) in to_currency, rounded the way hold_booking rounds them."""
    nightly = convert(nightly_rate, currency, to_currency)
    return nightly, round(nightly * int(nights), 2)


def add(*amounts):
    return round(sum(float(a) for a in amounts), 2)
