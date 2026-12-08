import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from app.services.heston.model import HestonParams, price_heston_cf
from app.services.implied_volatility.solver import solve_implied_volatility
from app.services.pricing.validation import OptionType, validate_finite, validate_option_type


@dataclass(frozen=True)
class HestonQuoteInput:
    """Option observation for Heston calibration."""

    strike: float
    maturity_years: float
    market_price: float
    option_type: OptionType = "call"


@dataclass(frozen=True)
class HestonCalibratedPoint:
    """Market vs calibrated Heston comparison at one option contract."""

    strike: float
    maturity_years: float
    option_type: OptionType
    market_price: float
    model_price: float
    price_residual: float
    market_iv: float | None
    model_iv: float | None


@dataclass(frozen=True)
class HestonCalibrationResult:
    """Result of calibrating Heston stochastic volatility to cross-sectional option quotes."""

    params: HestonParams
    feller_satisfied: bool
    feller_ratio: float
    converged: bool
    optimizer_status: int
    optimizer_message: str
    iterations: int
    rmse_price: float
    rmse_iv: float | None
    max_abs_price_error: float
    runtime_ms: float
    points: list[HestonCalibratedPoint]
    notes: list[str]


def generate_synthetic_heston_quotes(
    spot: float = 100.0,
    rate: float = 0.04,
    dividend_yield: float = 0.01,
    true_params: HestonParams | None = None,
) -> list[HestonQuoteInput]:
    """Generate clearly labelled synthetic Heston prices for calibration demos & tests."""
    params = true_params or HestonParams(v0=0.04, kappa=2.0, theta=0.05, xi=0.35, rho=-0.65)
    strikes = [85.0, 92.5, 100.0, 107.5, 115.0]
    maturities = [0.25, 0.75]
    quotes: list[HestonQuoteInput] = []
    for t in maturities:
        for k in strikes:
            opt: OptionType = "put" if k < spot else "call"
            p = price_heston_cf(spot, k, t, rate, dividend_yield, params, opt, upper_limit=160.0).price
            quotes.append(
                HestonQuoteInput(
                    strike=k,
                    maturity_years=t,
                    market_price=round(p, 6),
                    option_type=opt,
                )
            )
    return quotes


def calibrate_heston(
    quotes: list[HestonQuoteInput],
    spot: float,
    rate: float,
    dividend_yield: float = 0.0,
    initial_guess: HestonParams | None = None,
) -> HestonCalibrationResult:
    """
    Calibrate Heston parameters (v0, kappa, theta, xi, rho) via bounded nonlinear least squares
    minimizing option-price residuals.
    """
    t0 = time.perf_counter()
    s = validate_finite("spot", spot)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    if s <= 0.0:
        raise ValueError("spot must be strictly positive.")
    if len(quotes) < 5:
        raise ValueError("At least 5 option quotes are required to calibrate 5 Heston parameters.")

    validated: list[HestonQuoteInput] = []
    for qt in quotes:
        k = validate_finite("strike", qt.strike)
        t = validate_finite("maturity_years", qt.maturity_years)
        mkt = validate_finite("market_price", qt.market_price)
        opt = validate_option_type(qt.option_type)
        if k <= 0.0 or t <= 0.0 or mkt < 0.0:
            raise ValueError("Each Heston calibration quote must have strike > 0, maturity > 0, price >= 0.")
        validated.append(HestonQuoteInput(strike=k, maturity_years=t, market_price=mkt, option_type=opt))

    # Bounds: v0, kappa, theta, xi, rho
    lb = np.array([1e-4, 0.05, 1e-4, 0.02, -0.98], dtype=np.float64)
    ub = np.array([1.5, 12.0, 1.5, 2.5, 0.98], dtype=np.float64)

    g = initial_guess or HestonParams(v0=0.05, kappa=1.8, theta=0.05, xi=0.30, rho=-0.50)
    x0 = np.clip(np.array([g.v0, g.kappa, g.theta, g.xi, g.rho], dtype=np.float64), lb + 1e-4, ub - 1e-4)

    mkt_prices = np.array([qt.market_price for qt in validated], dtype=np.float64)

    def residuals(x: np.ndarray) -> np.ndarray:
        cand = HestonParams(
            v0=float(x[0]),
            kappa=float(x[1]),
            theta=float(x[2]),
            xi=float(x[3]),
            rho=float(x[4]),
        )
        preds = np.array(
            [
                price_heston_cf(
                    s, qt.strike, qt.maturity_years, r, q, cand, qt.option_type, upper_limit=140.0
                ).price
                for qt in validated
            ],
            dtype=np.float64,
        )
        return preds - mkt_prices

    opt_res = least_squares(
        residuals,
        x0,
        bounds=(lb, ub),
        method="trf",
        ftol=1e-7,
        xtol=1e-7,
        gtol=1e-7,
        max_nfev=120,
    )

    fitted = HestonParams(
        v0=float(opt_res.x[0]),
        kappa=float(opt_res.x[1]),
        theta=float(opt_res.x[2]),
        xi=float(opt_res.x[3]),
        rho=float(opt_res.x[4]),
    )

    points: list[HestonCalibratedPoint] = []
    iv_sq_errs: list[float] = []
    price_errs: list[float] = []

    for qt in validated:
        mod_p = price_heston_cf(
            s, qt.strike, qt.maturity_years, r, q, fitted, qt.option_type, upper_limit=200.0
        ).price
        p_err = mod_p - qt.market_price
        price_errs.append(p_err)

        mkt_iv_res = solve_implied_volatility(
            qt.market_price, s, qt.strike, qt.maturity_years, r, q, qt.option_type
        )
        mod_iv_res = solve_implied_volatility(
            mod_p, s, qt.strike, qt.maturity_years, r, q, qt.option_type
        )
        mkt_iv = mkt_iv_res.implied_volatility if mkt_iv_res.converged else None
        mod_iv = mod_iv_res.implied_volatility if mod_iv_res.converged else None
        if mkt_iv is not None and mod_iv is not None:
            iv_sq_errs.append((mod_iv - mkt_iv) ** 2)

        points.append(
            HestonCalibratedPoint(
                strike=qt.strike,
                maturity_years=qt.maturity_years,
                option_type=qt.option_type,
                market_price=qt.market_price,
                model_price=mod_p,
                price_residual=p_err,
                market_iv=mkt_iv,
                model_iv=mod_iv,
            )
        )

    rmse_price = float(np.sqrt(np.mean(np.square(price_errs))))
    max_abs_p = float(np.max(np.abs(price_errs)))
    rmse_iv = float(np.sqrt(np.mean(iv_sq_errs))) if iv_sq_errs else None

    notes = [
        "Calibrated parameters reflect a static cross-sectional least-squares fit and do not imply true physical or dynamic variance trajectories.",
        "Heston calibration is non-convex; results depend on initial parameter selection and bounded optimization tolerance.",
    ]

    return HestonCalibrationResult(
        params=fitted,
        feller_satisfied=fitted.feller_satisfied,
        feller_ratio=fitted.feller_ratio,
        converged=bool(opt_res.success),
        optimizer_status=int(opt_res.status),
        optimizer_message=str(opt_res.message),
        iterations=int(opt_res.nfev),
        rmse_price=rmse_price,
        rmse_iv=rmse_iv,
        max_abs_price_error=max_abs_p,
        runtime_ms=(time.perf_counter() - t0) * 1000.0,
        points=points,
        notes=notes,
    )
