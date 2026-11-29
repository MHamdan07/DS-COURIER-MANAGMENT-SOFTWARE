from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANTIZE = Decimal("0.01")
FUEL_QUANTIZE = Decimal("0.001")


def to_decimal(value, quantize=None) -> Decimal:
    """
    Safely convert an input to Decimal. Floats are explicitly disallowed
    to prevent precision loss and arithmetic inaccuracies.
    """
    if value is None:
        return Decimal("0.00") if quantize == MONEY_QUANTIZE else Decimal("0")

    if isinstance(value, float):
        raise TypeError(
            f"Float value {value!r} is not allowed for currency or fuel quantities. Use Decimal or string."
        )

    dec_val = Decimal(str(value))
    if quantize is not None:
        return dec_val.quantize(quantize, rounding=ROUND_HALF_UP)
    return dec_val


def quantize_money(value) -> Decimal:
    return to_decimal(value, quantize=MONEY_QUANTIZE)


def quantize_fuel(value) -> Decimal:
    return to_decimal(value, quantize=FUEL_QUANTIZE)
