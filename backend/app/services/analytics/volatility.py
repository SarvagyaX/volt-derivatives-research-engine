import math
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PriceObservation:
    """Single validated date/price observation."""

    date: str
    price: float


@dataclass(frozen=True)
class RollingWindowSummary:
    """Summary statistics for a rolling historical volatility window."""

    window: int
    latest_annualized_vol: float | None
    mean_annualized_vol: float | None
    min_annualized_vol: float | None
    max_annualized_vol: float | None
    valid_points: int


@dataclass(frozen=True)
class VolatilitySeriesPoint:
    """Single timestamped point with price, log return, and rolling volatilities."""

    date: str
    price: float
    log_return: float | None
    rolling_vols: dict[int, float | None]


@dataclass(frozen=True)
class HistoricalVolatilityResult:
    """Complete historical volatility calculation output."""

    observations_count: int
    returns_count: int
    annualization_factor: int
    estimator: str
    ddof: int
    full_sample_daily_vol: float
    full_sample_annualized_vol: float
    mean_daily_log_return: float
    windows: list[int]
    window_summaries: list[RollingWindowSummary]
    series: list[VolatilitySeriesPoint]
    methodology_notes: list[str]


def compute_historical_volatility(
    observations: list[PriceObservation],
    windows: list[int] | None = None,
    annualization_factor: int = 252,
    use_sample_std: bool = True,
) -> HistoricalVolatilityResult:
    """
    Compute log-return historical volatility and rolling realized volatility windows.

    HV = std(log returns) * sqrt(annualization_factor)
    """
    if len(observations) < 3:
        raise ValueError("At least 3 price observations (2 log returns) are required to compute volatility.")
    if annualization_factor < 1 or annualization_factor > 366:
        raise ValueError(f"annualization_factor must be between 1 and 366 (got {annualization_factor}).")

    selected_windows = sorted(set(windows or [10, 21, 63]))
    if not selected_windows:
        raise ValueError("At least one rolling window must be provided.")
    for w in selected_windows:
        if not isinstance(w, int) or isinstance(w, bool) or w < 2:
            raise ValueError(f"Each rolling window must be an integer >= 2 (got {w}).")

    dates = [obs.date for obs in observations]
    prices = np.array([obs.price for obs in observations], dtype=np.float64)

    if np.any(~np.isfinite(prices)) or np.any(prices <= 0.0):
        raise ValueError("All prices must be finite and strictly positive.")

    ddof = 1 if use_sample_std else 0
    estimator_name = "sample_std (ddof=1)" if use_sample_std else "population_std (ddof=0)"

    log_returns = np.empty(len(prices), dtype=np.float64)
    log_returns[0] = np.nan
    log_returns[1:] = np.log(prices[1:] / prices[:-1])

    valid_returns = log_returns[1:]
    if len(valid_returns) <= ddof:
        raise ValueError("Insufficient return observations for the chosen standard deviation ddof.")

    daily_vol = float(np.std(valid_returns, ddof=ddof))
    ann_scale = math.sqrt(float(annualization_factor))
    ann_vol = daily_vol * ann_scale
    mean_ret = float(np.mean(valid_returns))

    ret_series = pd.Series(log_returns)
    rolling_map: dict[int, pd.Series] = {}
    window_summaries: list[RollingWindowSummary] = []

    for w in selected_windows:
        roll_std = ret_series.rolling(window=w, min_periods=w).std(ddof=ddof) * ann_scale
        rolling_map[w] = roll_std
        valid_vals = roll_std.dropna()
        if len(valid_vals) > 0:
            window_summaries.append(
                RollingWindowSummary(
                    window=w,
                    latest_annualized_vol=float(valid_vals.iloc[-1]),
                    mean_annualized_vol=float(valid_vals.mean()),
                    min_annualized_vol=float(valid_vals.min()),
                    max_annualized_vol=float(valid_vals.max()),
                    valid_points=int(len(valid_vals)),
                )
            )
        else:
            window_summaries.append(
                RollingWindowSummary(
                    window=w,
                    latest_annualized_vol=None,
                    mean_annualized_vol=None,
                    min_annualized_vol=None,
                    max_annualized_vol=None,
                    valid_points=0,
                )
            )

    series_points: list[VolatilitySeriesPoint] = []
    for idx in range(len(observations)):
        lr = None if idx == 0 or not math.isfinite(float(log_returns[idx])) else float(log_returns[idx])
        r_vols: dict[int, float | None] = {}
        for w in selected_windows:
            val = rolling_map[w].iloc[idx]
            r_vols[w] = None if pd.isna(val) else float(val)
        series_points.append(
            VolatilitySeriesPoint(
                date=dates[idx],
                price=float(prices[idx]),
                log_return=lr,
                rolling_vols=r_vols,
            )
        )

    notes = [
        "Daily returns are computed as continuously compounded log returns: r_t = ln(P_t / P_{t-1}).",
        f"Historical volatility uses {estimator_name} multiplied by sqrt({annualization_factor}).",
        "Rolling windows require a full window of return observations before reporting a value.",
    ]

    return HistoricalVolatilityResult(
        observations_count=len(observations),
        returns_count=len(valid_returns),
        annualization_factor=annualization_factor,
        estimator=estimator_name,
        ddof=ddof,
        full_sample_daily_vol=daily_vol,
        full_sample_annualized_vol=ann_vol,
        mean_daily_log_return=mean_ret,
        windows=selected_windows,
        window_summaries=window_summaries,
        series=series_points,
        methodology_notes=notes,
    )
