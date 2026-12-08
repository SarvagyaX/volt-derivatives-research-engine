import math
from typing import Literal

OptionType = Literal["call", "put"]
ExerciseStyle = Literal["european", "american"]


def validate_finite(name: str, value: float) -> float:
    """Ensure a numeric input is a finite float."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{name} must be a real number.")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite (got {value}).")
    return val


def validate_option_type(option_type: str) -> OptionType:
    """Validate and normalize option type."""
    normalized = option_type.strip().lower()
    if normalized not in ("call", "put"):
        raise ValueError(f"option_type must be 'call' or 'put' (got {option_type!r}).")
    return normalized  # type: ignore[return-value]


def validate_exercise_style(exercise_style: str) -> ExerciseStyle:
    """Validate and normalize exercise style."""
    normalized = exercise_style.strip().lower()
    if normalized not in ("european", "american"):
        raise ValueError(f"exercise_style must be 'european' or 'american' (got {exercise_style!r}).")
    return normalized  # type: ignore[return-value]


def validate_contract_inputs(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
) -> tuple[float, float, float, float, float, float]:
    """Validate standard Black-Scholes / binomial option parameters."""
    s = validate_finite("spot", spot)
    k = validate_finite("strike", strike)
    t = validate_finite("time_to_maturity", time_to_maturity)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    sigma = validate_finite("volatility", volatility)

    if s <= 0.0:
        raise ValueError(f"spot must be strictly positive (got {s}).")
    if k <= 0.0:
        raise ValueError(f"strike must be strictly positive (got {k}).")
    if t < 0.0:
        raise ValueError(f"time_to_maturity must be non-negative (got {t}).")
    if sigma < 0.0:
        raise ValueError(f"volatility must be non-negative (got {sigma}).")

    return s, k, t, r, q, sigma


def intrinsic_value(spot: float, strike: float, option_type: OptionType) -> float:
    """Compute option intrinsic value at spot."""
    if option_type == "call":
        return max(spot - strike, 0.0)
    return max(strike - spot, 0.0)
