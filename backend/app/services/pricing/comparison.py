from dataclasses import dataclass

from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import OptionType


@dataclass(frozen=True)
class ConvergencePoint:
    """Single step-count point in CRR-to-BSM convergence profile."""

    steps: int
    european_binomial_price: float
    american_binomial_price: float
    european_error_vs_bsm: float
    early_exercise_premium: float


@dataclass(frozen=True)
class PricingComparisonResult:
    """Comparison across Black-Scholes-Merton and CRR Binomial models."""

    black_scholes_european_price: float
    binomial_european_price: float
    binomial_american_price: float
    european_model_difference: float
    european_relative_difference_pct: float | None
    american_early_exercise_premium: float
    steps: int
    convergence_series: list[ConvergencePoint]
    assumptions: list[str]
    notes: list[str]


def compare_pricing_models(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
    steps: int = 200,
    convergence_steps: list[int] | None = None,
) -> PricingComparisonResult:
    """
    Compare BSM (European) against CRR Binomial (European and American) across step counts.
    """
    bsm = price_black_scholes(
        spot=spot,
        strike=strike,
        time_to_maturity=time_to_maturity,
        rate=rate,
        dividend_yield=dividend_yield,
        volatility=volatility,
        option_type=option_type,
    )
    bin_euro = price_binomial_crr(
        spot=spot,
        strike=strike,
        time_to_maturity=time_to_maturity,
        rate=rate,
        dividend_yield=dividend_yield,
        volatility=volatility,
        option_type=option_type,
        exercise_style="european",
        steps=steps,
    )
    bin_amer = price_binomial_crr(
        spot=spot,
        strike=strike,
        time_to_maturity=time_to_maturity,
        rate=rate,
        dividend_yield=dividend_yield,
        volatility=volatility,
        option_type=option_type,
        exercise_style="american",
        steps=steps,
    )

    grid = convergence_steps or sorted({10, 25, 50, 100, 200, 400, steps})
    convergence_series: list[ConvergencePoint] = []
    for n in grid:
        if n < 1:
            continue
        euro_n = price_binomial_crr(
            spot=spot,
            strike=strike,
            time_to_maturity=time_to_maturity,
            rate=rate,
            dividend_yield=dividend_yield,
            volatility=volatility,
            option_type=option_type,
            exercise_style="european",
            steps=n,
        )
        amer_n = price_binomial_crr(
            spot=spot,
            strike=strike,
            time_to_maturity=time_to_maturity,
            rate=rate,
            dividend_yield=dividend_yield,
            volatility=volatility,
            option_type=option_type,
            exercise_style="american",
            steps=n,
        )
        convergence_series.append(
            ConvergencePoint(
                steps=n,
                european_binomial_price=euro_n.price,
                american_binomial_price=amer_n.price,
                european_error_vs_bsm=euro_n.price - bsm.price,
                early_exercise_premium=amer_n.price - euro_n.price,
            )
        )

    diff = bin_euro.price - bsm.price
    rel_diff = (abs(diff) / bsm.price * 100.0) if bsm.price > 1e-12 else None
    early_premium = bin_amer.price - bin_euro.price

    assumptions = [
        "Constant risk-free interest rate (r), continuous dividend yield (q), and volatility (sigma).",
        "Frictionless market with continuous trading (BSM) or discrete time steps dt = T / N (CRR).",
        "Lognormal underlying price distribution under the risk-neutral measure.",
    ]
    notes = [
        "European CRR binomial prices converge toward Black-Scholes-Merton as N increases, "
        "often exhibiting small odd-even oscillation around the strike.",
        "American option prices may strictly exceed European prices whenever early exercise is "
        "optimal (typically puts with r > 0, or calls with q > 0).",
    ]
    if option_type == "call" and dividend_yield <= 0.0 and rate >= 0.0:
        notes.append(
            "For a non-dividend-paying call (q <= 0, r >= 0), early exercise is never optimal; "
            "American and European call values coincide up to numerical tolerance."
        )

    return PricingComparisonResult(
        black_scholes_european_price=bsm.price,
        binomial_european_price=bin_euro.price,
        binomial_american_price=bin_amer.price,
        european_model_difference=diff,
        european_relative_difference_pct=rel_diff,
        american_early_exercise_premium=early_premium,
        steps=steps,
        convergence_series=convergence_series,
        assumptions=assumptions,
        notes=notes,
    )
