import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from app.services.pricing.validation import validate_finite

InstrumentType = Literal["call", "put", "stock"]
PositionSide = Literal["long", "short"]
StrategyPreset = Literal[
    "long_call",
    "short_call",
    "long_put",
    "short_put",
    "covered_call",
    "protective_put",
    "bull_call_spread",
    "bear_put_spread",
    "long_straddle",
    "long_strangle",
    "iron_condor",
    "custom",
]


@dataclass(frozen=True)
class StrategyLeg:
    """Single leg in a multi-leg options / underlying strategy."""

    instrument_type: InstrumentType
    side: PositionSide
    quantity: float
    multiplier: float
    strike: float | None = None
    premium: float = 0.0
    entry_price: float | None = None

    def validate(self) -> None:
        if self.instrument_type not in ("call", "put", "stock"):
            raise ValueError(f"Invalid instrument_type: {self.instrument_type!r}.")
        if self.side not in ("long", "short"):
            raise ValueError(f"Invalid side: {self.side!r}.")
        q = validate_finite("quantity", self.quantity)
        m = validate_finite("multiplier", self.multiplier)
        if q <= 0.0:
            raise ValueError(f"Leg quantity must be positive (got {q}).")
        if m <= 0.0:
            raise ValueError(f"Leg multiplier must be positive (got {m}).")

        if self.instrument_type in ("call", "put"):
            if self.strike is None:
                raise ValueError("Option legs require a strike price.")
            k = validate_finite("strike", self.strike)
            prem = validate_finite("premium", self.premium)
            if k <= 0.0:
                raise ValueError(f"Option strike must be strictly positive (got {k}).")
            if prem < 0.0:
                raise ValueError(f"Option premium cannot be negative (got {prem}).")
        else:
            if self.entry_price is None:
                raise ValueError("Stock legs require an entry_price.")
            ep = validate_finite("entry_price", self.entry_price)
            if ep <= 0.0:
                raise ValueError(f"Stock entry_price must be strictly positive (got {ep}).")


@dataclass(frozen=True)
class PayoffPoint:
    """Single spot point on the strategy payoff / P&L curve."""

    spot: float
    expiration_payoff: float
    net_pnl: float


@dataclass(frozen=True)
class StrategyAnalysisResult:
    """Full analytical payoff, P/L, breakeven, and extremum summary."""

    strategy_name: str
    legs: list[StrategyLeg]
    net_option_premium: float
    premium_cashflow_label: str
    breakeven_points: list[float]
    max_profit: float | None
    max_loss: float | None
    is_max_profit_unbounded: bool
    is_max_loss_unbounded: bool
    curve: list[PayoffPoint]
    notes: list[str]


def _leg_sign(side: PositionSide) -> float:
    return 1.0 if side == "long" else -1.0


def _evaluate_leg_at_spot(leg: StrategyLeg, spot: float) -> tuple[float, float]:
    """Return (expiration_payoff_excluding_option_premium, net_pnl) for one leg at spot."""
    scale = _leg_sign(leg.side) * leg.quantity * leg.multiplier
    if leg.instrument_type == "call":
        assert leg.strike is not None
        intrinsic = max(spot - leg.strike, 0.0)
        payoff = scale * intrinsic
        pnl = scale * (intrinsic - leg.premium)
        return payoff, pnl
    if leg.instrument_type == "put":
        assert leg.strike is not None
        intrinsic = max(leg.strike - spot, 0.0)
        payoff = scale * intrinsic
        pnl = scale * (intrinsic - leg.premium)
        return payoff, pnl
    # Stock leg: payoff and P/L measured against entry_price cost basis
    assert leg.entry_price is not None
    stock_pnl = scale * (spot - leg.entry_price)
    return stock_pnl, stock_pnl


def _evaluate_portfolio(legs: list[StrategyLeg], spot: float) -> tuple[float, float]:
    total_payoff = 0.0
    total_pnl = 0.0
    for leg in legs:
        p, pnl = _evaluate_leg_at_spot(leg, spot)
        total_payoff += p
        total_pnl += pnl
    return total_payoff, total_pnl


def _terminal_slope(legs: list[StrategyLeg]) -> float:
    """Slope d(Net P/L)/dS as S -> +infinity."""
    slope = 0.0
    for leg in legs:
        if leg.instrument_type in ("call", "stock"):
            slope += _leg_sign(leg.side) * leg.quantity * leg.multiplier
    return slope


def _find_exact_breakevens(legs: list[StrategyLeg]) -> list[float]:
    """Find exact analytical breakeven spot prices >= 0 for piecewise-linear P/L."""
    strikes = sorted({float(leg.strike) for leg in legs if leg.instrument_type in ("call", "put") and leg.strike})
    knots = [0.0] + [k for k in strikes if k > 0.0]
    breakevens: list[float] = []
    eps = 1e-9

    def add_root(val: float) -> None:
        if val < -eps:
            return
        v = max(val, 0.0)
        if not any(abs(existing - v) < 1e-6 for existing in breakevens):
            breakevens.append(round(v, 6))

    for i in range(len(knots) - 1):
        a = knots[i]
        b = knots[i + 1]
        _, ya = _evaluate_portfolio(legs, a)
        _, yb = _evaluate_portfolio(legs, b)
        if abs(ya) <= eps and abs(yb) <= eps:
            # Flat zero region: record boundary endpoints if useful
            continue
        if abs(ya) <= eps:
            add_root(a)
        if (ya < -eps and yb > eps) or (ya > eps and yb < -eps):
            root = a - ya * (b - a) / (yb - ya)
            add_root(root)

    last_knot = knots[-1]
    _, y_last = _evaluate_portfolio(legs, last_knot)
    if abs(y_last) <= eps:
        add_root(last_knot)

    slope_inf = _terminal_slope(legs)
    if abs(slope_inf) > 1e-12 and ((y_last < -eps and slope_inf > 0.0) or (y_last > eps and slope_inf < 0.0)):
        root_inf = last_knot - y_last / slope_inf
        if root_inf > last_knot + eps:
            add_root(root_inf)

    return sorted(breakevens)


def analyze_strategy_payoff(
    legs: list[StrategyLeg],
    min_spot: float,
    max_spot: float,
    points: int = 121,
    strategy_name: str = "Custom Strategy",
) -> StrategyAnalysisResult:
    """Compute expiration payoff, net P/L, breakevens, and max profit/loss for multi-leg strategies."""
    if not legs:
        raise ValueError("At least one leg is required.")
    for leg in legs:
        leg.validate()

    s_min = validate_finite("min_spot", min_spot)
    s_max = validate_finite("max_spot", max_spot)
    if s_min < 0.0:
        raise ValueError(f"min_spot must be non-negative (got {s_min}).")
    if s_max <= s_min:
        raise ValueError("max_spot must be strictly greater than min_spot.")
    if not isinstance(points, int) or isinstance(points, bool) or points < 2 or points > 1000:
        raise ValueError("points must be an integer between 2 and 1000.")

    # Net option cashflow: negative => net debit paid, positive => net credit received
    net_option_cashflow = 0.0
    for leg in legs:
        if leg.instrument_type in ("call", "put"):
            net_option_cashflow += -_leg_sign(leg.side) * leg.quantity * leg.multiplier * leg.premium

    if net_option_cashflow > 1e-9:
        cashflow_label = "Net Credit Received"
    elif net_option_cashflow < -1e-9:
        cashflow_label = "Net Debit Paid"
    else:
        cashflow_label = "Zero Net Option Premium"

    # Breakpoints for exact max profit / max loss
    strikes = sorted({float(leg.strike) for leg in legs if leg.instrument_type in ("call", "put") and leg.strike})
    knots = [0.0] + [k for k in strikes if k > 0.0]
    knot_pnls = [_evaluate_portfolio(legs, k)[1] for k in knots]
    slope_inf = _terminal_slope(legs)

    unbounded_profit = slope_inf > 1e-12
    unbounded_loss = slope_inf < -1e-12

    max_profit = None if unbounded_profit else float(max(knot_pnls))
    max_loss = None if unbounded_loss else float(min(knot_pnls))
    breakevens = _find_exact_breakevens(legs)

    # Ensure strikes inside [min_spot, max_spot] appear cleanly in grid for sharp corners
    base_grid = np.linspace(s_min, s_max, points)
    extra_knots = [k for k in strikes if s_min <= k <= s_max]
    spot_grid = np.unique(np.concatenate([base_grid, np.array(extra_knots, dtype=np.float64)]))

    curve: list[PayoffPoint] = []
    for s_val in spot_grid:
        s_float = float(s_val)
        payoff, pnl = _evaluate_portfolio(legs, s_float)
        curve.append(
            PayoffPoint(
                spot=s_float,
                expiration_payoff=payoff,
                net_pnl=pnl,
            )
        )

    notes = [
        "Expiration payoff reflects terminal intrinsic option value (and stock gain/loss vs entry) "
        "before option premiums.",
        "Net P/L equals Expiration Payoff plus initial option premium cashflow (debits negative, credits positive).",
        "All option contract multipliers are applied explicitly per leg.",
    ]

    return StrategyAnalysisResult(
        strategy_name=strategy_name,
        legs=legs,
        net_option_premium=net_option_cashflow,
        premium_cashflow_label=cashflow_label,
        breakeven_points=breakevens,
        max_profit=max_profit,
        max_loss=max_loss,
        is_max_profit_unbounded=unbounded_profit,
        is_max_loss_unbounded=unbounded_loss,
        curve=curve,
        notes=notes,
    )


def build_preset_legs(
    preset: StrategyPreset,
    spot: float = 100.0,
    multiplier: float = 100.0,
) -> tuple[str, list[StrategyLeg]]:
    """Construct clean educational reference legs for supported strategy presets."""
    s = round(spot, 2)
    presets: dict[StrategyPreset, tuple[str, list[StrategyLeg]]] = {
        "long_call": (
            "Long Call",
            [StrategyLeg("call", "long", 1, multiplier, strike=s, premium=5.20)],
        ),
        "short_call": (
            "Short Call",
            [StrategyLeg("call", "short", 1, multiplier, strike=s, premium=5.20)],
        ),
        "long_put": (
            "Long Put",
            [StrategyLeg("put", "long", 1, multiplier, strike=s, premium=4.80)],
        ),
        "short_put": (
            "Short Put",
            [StrategyLeg("put", "short", 1, multiplier, strike=s, premium=4.80)],
        ),
        "covered_call": (
            "Covered Call",
            [
                StrategyLeg("stock", "long", 1, multiplier, entry_price=s),
                StrategyLeg("call", "short", 1, multiplier, strike=round(s * 1.05, 2), premium=3.10),
            ],
        ),
        "protective_put": (
            "Protective Put",
            [
                StrategyLeg("stock", "long", 1, multiplier, entry_price=s),
                StrategyLeg("put", "long", 1, multiplier, strike=round(s * 0.95, 2), premium=2.90),
            ],
        ),
        "bull_call_spread": (
            "Bull Call Spread",
            [
                StrategyLeg("call", "long", 1, multiplier, strike=round(s * 0.95, 2), premium=7.40),
                StrategyLeg("call", "short", 1, multiplier, strike=round(s * 1.05, 2), premium=2.80),
            ],
        ),
        "bear_put_spread": (
            "Bear Put Spread",
            [
                StrategyLeg("put", "long", 1, multiplier, strike=round(s * 1.05, 2), premium=7.20),
                StrategyLeg("put", "short", 1, multiplier, strike=round(s * 0.95, 2), premium=2.70),
            ],
        ),
        "long_straddle": (
            "Long Straddle",
            [
                StrategyLeg("call", "long", 1, multiplier, strike=s, premium=5.20),
                StrategyLeg("put", "long", 1, multiplier, strike=s, premium=4.80),
            ],
        ),
        "long_strangle": (
            "Long Strangle",
            [
                StrategyLeg("put", "long", 1, multiplier, strike=round(s * 0.95, 2), premium=2.90),
                StrategyLeg("call", "long", 1, multiplier, strike=round(s * 1.05, 2), premium=3.10),
            ],
        ),
        "iron_condor": (
            "Iron Condor",
            [
                StrategyLeg("put", "long", 1, multiplier, strike=round(s * 0.85, 2), premium=1.10),
                StrategyLeg("put", "short", 1, multiplier, strike=round(s * 0.95, 2), premium=2.90),
                StrategyLeg("call", "short", 1, multiplier, strike=round(s * 1.05, 2), premium=3.10),
                StrategyLeg("call", "long", 1, multiplier, strike=round(s * 1.15, 2), premium=1.20),
            ],
        ),
        "custom": (
            "Custom Strategy",
            [StrategyLeg("call", "long", 1, multiplier, strike=s, premium=5.00)],
        ),
    }
    if preset not in presets:
        raise ValueError(f"Unsupported strategy preset: {preset!r}.")
    return presets[preset]


def ensure_no_nan(val: float | None) -> float | None:
    if val is None:
        return None
    if not math.isfinite(val):
        raise ValueError("Non-finite payoff value encountered.")
    return val
