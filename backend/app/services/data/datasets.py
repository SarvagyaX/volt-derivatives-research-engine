import hashlib
import io
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from app.services.analytics.volatility import PriceObservation
from app.services.implied_volatility.solver import solve_implied_volatility
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import OptionType


def sanitize_filename(filename: str) -> str:
    """Strip directory components to prevent path traversal and enforce a safe basename."""
    normalized = (filename or "upload.csv").replace("\\", "/")
    clean = Path(normalized).name.strip()
    clean = re.sub(r'[<>:"|?*\x00-\x1f]', "_", clean)
    if not clean or clean in (".", ".."):
        return "upload.csv"
    return clean[:200]


@dataclass(frozen=True)
class ParsedDataset:
    """Validated historical price dataset ready for persistence and volatility analytics."""

    name: str
    source_description: str
    data_mode: str
    is_synthetic: bool
    observations: list[PriceObservation]
    row_count: int
    start_date: str
    end_date: str
    sha256_checksum: str
    warnings: list[str]
    dataset_type: str = "historical_prices"
    data_frequency: str = "daily"


@dataclass(frozen=True)
class OptionChainObservation:
    """Validated option-chain contract row with explicit quote provenance."""

    observation_date: str
    underlying: str
    spot: float
    strike: float
    expiry: str
    maturity_years: float
    option_type: OptionType
    bid: float | None
    ask: float | None
    mid_price: float | None
    last_price: float | None
    selected_price: float
    price_source_used: str
    volume: float | None
    open_interest: float | None
    rate: float
    dividend_yield: float


@dataclass(frozen=True)
class ParsedOptionChainDataset:
    """Validated structured option-chain CSV dataset."""

    name: str
    source_description: str
    data_mode: str
    is_synthetic: bool
    observations: list[OptionChainObservation]
    row_count: int
    start_date: str
    end_date: str
    sha256_checksum: str
    warnings: list[str]
    dataset_type: str = "option_chain"
    data_frequency: str = "snapshot"


def parse_and_validate_csv(
    raw_bytes: bytes,
    filename: str,
    source_description: str = "User-uploaded CSV historical price series",
) -> ParsedDataset:
    """
    Strictly validate an uploaded historical price CSV.

    Checks:
    - Required date and price columns (case-insensitive: 'date' and 'price' or 'close').
    - Non-empty dataset with at least 3 rows.
    - Missing values in date or price columns.
    - Valid date parsing and numeric price types.
    - Strictly positive, finite prices.
    - Duplicate dates.
    - Strictly ascending chronological ordering.
    """
    if not raw_bytes or not raw_bytes.strip():
        raise ValueError("Uploaded CSV file is empty.")

    checksum = hashlib.sha256(raw_bytes).hexdigest()

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"CSV file must be UTF-8 encoded: {exc}") from exc

    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise ValueError(f"Unable to parse CSV structure: {exc}") from exc

    if df.empty:
        raise ValueError("CSV contains headers but no data rows.")

    col_lookup = {col.strip().lower(): col for col in df.columns}
    date_col = col_lookup.get("date")
    price_col = col_lookup.get("price") or col_lookup.get("close")

    if date_col is None:
        raise ValueError("CSV is missing required 'date' column. Found columns: " + ", ".join(df.columns.tolist()))
    if price_col is None:
        raise ValueError(
            "CSV is missing required 'price' (or 'close') column. Found columns: " + ", ".join(df.columns.tolist())
        )

    observations: list[PriceObservation] = []
    seen_dates: set[str] = set()
    prev_dt: pd.Timestamp | None = None

    for row_idx, row in df.iterrows():
        line_no = int(row_idx) + 2
        raw_date = str(row[date_col]).strip()
        raw_price = str(row[price_col]).strip()

        if raw_date == "" or raw_date.lower() in ("na", "nan", "null", "none"):
            raise ValueError(f"Row {line_no}: Missing date value.")
        if raw_price == "" or raw_price.lower() in ("na", "nan", "null", "none"):
            raise ValueError(f"Row {line_no}: Missing price value.")

        parsed_dt = pd.to_datetime(raw_date, format="mixed", errors="coerce")
        if pd.isna(parsed_dt):
            raise ValueError(f"Row {line_no}: Invalid date format ({raw_date!r}).")
        iso_date = parsed_dt.strftime("%Y-%m-%d")

        if iso_date in seen_dates:
            raise ValueError(f"Row {line_no}: Duplicate date detected ({iso_date}).")
        seen_dates.add(iso_date)

        if prev_dt is not None and parsed_dt <= prev_dt:
            raise ValueError(
                f"Row {line_no}: Dates must be in strictly ascending chronological order "
                f"({iso_date} follows {prev_dt.strftime('%Y-%m-%d')})."
            )
        prev_dt = parsed_dt

        try:
            price_val = float(raw_price)
        except ValueError as exc:
            raise ValueError(f"Row {line_no}: Invalid numeric price ({raw_price!r}).") from exc

        if not math.isfinite(price_val) or price_val <= 0.0:
            raise ValueError(f"Row {line_no}: Price must be finite and strictly positive (got {price_val}).")

        observations.append(PriceObservation(date=iso_date, price=price_val))

    if len(observations) < 3:
        raise ValueError(
            f"CSV must contain at least 3 valid observations for volatility analysis (got {len(observations)})."
        )

    warnings: list[str] = []
    if price_col.strip().lower() == "close" and "price" not in col_lookup:
        warnings.append(f"Mapped column '{price_col}' as the underlying price series.")

    return ParsedDataset(
        name=sanitize_filename(filename),
        source_description=source_description.strip() or "User-uploaded CSV historical price series",
        data_mode="user_imported",
        is_synthetic=False,
        observations=observations,
        row_count=len(observations),
        start_date=observations[0].date,
        end_date=observations[-1].date,
        sha256_checksum=checksum,
        warnings=warnings,
    )


def _parse_optional_float(raw: str, field_name: str, line_no: int, allow_zero: bool = True) -> float | None:
    s = raw.strip()
    if s == "" or s.lower() in ("na", "nan", "null", "none"):
        return None
    try:
        val = float(s)
    except ValueError as exc:
        raise ValueError(f"Row {line_no}: Invalid numeric value for {field_name} ({raw!r}).") from exc
    if not math.isfinite(val):
        raise ValueError(f"Row {line_no}: Non-finite value for {field_name}.")
    if val < 0.0 or (not allow_zero and val <= 0.0):
        raise ValueError(
            f"Row {line_no}: {field_name} must be {'strictly positive' if not allow_zero else 'non-negative'} (got {val})."
        )
    return val


def _parse_optional_signed_float(
    raw: str, field_name: str, line_no: int, low: float = -0.5, high: float = 1.0
) -> float | None:
    s = raw.strip()
    if s == "" or s.lower() in ("na", "nan", "null", "none"):
        return None
    try:
        val = float(s)
    except ValueError as exc:
        raise ValueError(f"Row {line_no}: Invalid numeric value for {field_name} ({raw!r}).") from exc
    if not math.isfinite(val):
        raise ValueError(f"Row {line_no}: Non-finite value for {field_name}.")
    if val < low or val > high:
        raise ValueError(f"Row {line_no}: {field_name} must lie in [{low}, {high}] (got {val}).")
    return val


def parse_and_validate_option_chain_csv(
    raw_bytes: bytes,
    filename: str,
    source_description: str = "User-uploaded option-chain CSV",
    preferred_price_source: str = "mid",
    default_rate: float = 0.04,
    default_dividend_yield: float = 0.0,
) -> ParsedOptionChainDataset:
    """
    Strictly validate a structured option-chain CSV upload.

    Required columns (case-insensitive):
      observation_date, underlying, spot, strike, expiry, option_type
    Plus quote columns: bid & ask (for mid) and/or last_price (or price).
    Optional columns: volume, open_interest, rate, dividend_yield.
    """
    if not raw_bytes or not raw_bytes.strip():
        raise ValueError("Uploaded option-chain CSV file is empty.")
    if preferred_price_source not in ("mid", "last"):
        raise ValueError("preferred_price_source must be 'mid' or 'last'.")

    checksum = hashlib.sha256(raw_bytes).hexdigest()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"CSV file must be UTF-8 encoded: {exc}") from exc

    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise ValueError(f"Unable to parse option-chain CSV structure: {exc}") from exc

    if df.empty:
        raise ValueError("Option-chain CSV contains headers but no data rows.")

    cols = {c.strip().lower(): c for c in df.columns}
    required = ["observation_date", "underlying", "spot", "strike", "expiry", "option_type"]
    missing = [req for req in required if req not in cols]
    if missing:
        raise ValueError("Option-chain CSV is missing required column(s): " + ", ".join(missing))

    has_bid_ask = ("bid" in cols) and ("ask" in cols)
    last_col = cols.get("last_price") or cols.get("last") or cols.get("price")
    if not has_bid_ask and last_col is None:
        raise ValueError(
            "Option-chain CSV must provide either ('bid' and 'ask') columns or a 'last_price'/'price' column."
        )

    observations: list[OptionChainObservation] = []
    seen_contracts: set[tuple[str, str, str, float, str]] = set()
    warnings: list[str] = []

    for row_idx, row in df.iterrows():
        line_no = int(row_idx) + 2
        raw_obs_dt = str(row[cols["observation_date"]]).strip()
        raw_exp_dt = str(row[cols["expiry"]]).strip()
        underlying = str(row[cols["underlying"]]).strip().upper()
        opt_raw = str(row[cols["option_type"]]).strip().lower()

        if not underlying:
            raise ValueError(f"Row {line_no}: Missing underlying identifier.")
        if opt_raw in ("c", "call"):
            opt_type: OptionType = "call"
        elif opt_raw in ("p", "put"):
            opt_type = "put"
        else:
            raise ValueError(f"Row {line_no}: Invalid option_type ({opt_raw!r}); expected 'call' or 'put'.")

        obs_dt = pd.to_datetime(raw_obs_dt, format="mixed", errors="coerce")
        exp_dt = pd.to_datetime(raw_exp_dt, format="mixed", errors="coerce")
        if pd.isna(obs_dt):
            raise ValueError(f"Row {line_no}: Invalid observation_date ({raw_obs_dt!r}).")
        if pd.isna(exp_dt):
            raise ValueError(f"Row {line_no}: Invalid expiry date ({raw_exp_dt!r}).")

        obs_iso = obs_dt.strftime("%Y-%m-%d")
        exp_iso = exp_dt.strftime("%Y-%m-%d")
        days_to_exp = (exp_dt - obs_dt).days
        if days_to_exp <= 0:
            raise ValueError(f"Row {line_no}: Expiry ({exp_iso}) must be strictly after observation_date ({obs_iso}).")
        maturity_years = days_to_exp / 365.0

        spot_val = _parse_optional_float(str(row[cols["spot"]]), "spot", line_no, allow_zero=False)
        strike_val = _parse_optional_float(str(row[cols["strike"]]), "strike", line_no, allow_zero=False)
        assert spot_val is not None and strike_val is not None

        contract_key = (obs_iso, underlying, exp_iso, strike_val, opt_type)
        if contract_key in seen_contracts:
            raise ValueError(
                f"Row {line_no}: Duplicate option contract ({underlying} {exp_iso} {strike_val} {opt_type})."
            )
        seen_contracts.add(contract_key)

        bid_val = _parse_optional_float(str(row[cols["bid"]]), "bid", line_no) if "bid" in cols else None
        ask_val = _parse_optional_float(str(row[cols["ask"]]), "ask", line_no) if "ask" in cols else None
        last_val = _parse_optional_float(str(row[last_col]), "last_price", line_no) if last_col else None

        if bid_val is not None and ask_val is not None and bid_val > ask_val + 1e-12:
            raise ValueError(f"Row {line_no}: Crossed bid/ask market (bid={bid_val} > ask={ask_val}).")

        mid_val = (0.5 * (bid_val + ask_val)) if (bid_val is not None and ask_val is not None) else None

        if preferred_price_source == "mid":
            if mid_val is not None:
                selected_price = mid_val
                src_used = "mid"
            elif last_val is not None:
                selected_price = last_val
                src_used = "last_fallback"
                warnings.append(f"Row {line_no}: Missing bid/ask; fell back to last_price.")
            else:
                raise ValueError(f"Row {line_no}: Missing both bid/ask and last_price.")
        else:
            if last_val is not None:
                selected_price = last_val
                src_used = "last"
            elif mid_val is not None:
                selected_price = mid_val
                src_used = "mid_fallback"
                warnings.append(f"Row {line_no}: Missing last_price; fell back to bid/ask midpoint.")
            else:
                raise ValueError(f"Row {line_no}: Missing both last_price and bid/ask.")

        vol_val = _parse_optional_float(str(row[cols["volume"]]), "volume", line_no) if "volume" in cols else None
        oi_val = (
            _parse_optional_float(str(row[cols["open_interest"]]), "open_interest", line_no)
            if "open_interest" in cols
            else None
        )
        parsed_rate = (
            _parse_optional_signed_float(str(row[cols["rate"]]), "rate", line_no)
            if "rate" in cols
            else None
        )
        parsed_div = (
            _parse_optional_signed_float(str(row[cols["dividend_yield"]]), "dividend_yield", line_no)
            if "dividend_yield" in cols
            else None
        )
        rate_val = parsed_rate if parsed_rate is not None else default_rate
        div_val = parsed_div if parsed_div is not None else default_dividend_yield

        observations.append(
            OptionChainObservation(
                observation_date=obs_iso,
                underlying=underlying,
                spot=spot_val,
                strike=strike_val,
                expiry=exp_iso,
                maturity_years=maturity_years,
                option_type=opt_type,
                bid=bid_val,
                ask=ask_val,
                mid_price=mid_val,
                last_price=last_val,
                selected_price=selected_price,
                price_source_used=src_used,
                volume=vol_val,
                open_interest=oi_val,
                rate=rate_val,
                dividend_yield=div_val,
            )
        )

    obs_dates = sorted({o.observation_date for o in observations})
    return ParsedOptionChainDataset(
        name=sanitize_filename(filename),
        source_description=source_description.strip() or "User-uploaded option-chain CSV",
        data_mode="user_imported",
        is_synthetic=False,
        observations=observations,
        row_count=len(observations),
        start_date=obs_dates[0],
        end_date=obs_dates[-1],
        sha256_checksum=checksum,
        warnings=warnings[:15],
    )


def generate_synthetic_demo_dataset(
    regime: str = "moderate_vol",
    days: int = 252,
    initial_spot: float = 100.0,
    seed: int = 42,
) -> ParsedDataset:
    """
    Generate a clearly labelled synthetic Geometric Brownian Motion dataset for demonstration.

    NEVER represented as real market data.
    """
    if days < 30 or days > 1500:
        raise ValueError("days must be between 30 and 1500.")
    if initial_spot <= 0.0 or not math.isfinite(initial_spot):
        raise ValueError("initial_spot must be strictly positive.")

    regimes = {
        "low_vol": (0.06, 0.14, "Low-Volatility Synthetic Regime (14% target sigma)"),
        "moderate_vol": (0.08, 0.22, "Moderate-Volatility Synthetic Regime (22% target sigma)"),
        "high_vol_shock": (0.04, 0.38, "Elevated-Volatility Synthetic Regime (38% target sigma)"),
    }
    if regime not in regimes:
        raise ValueError(f"Unsupported synthetic regime: {regime!r}.")

    mu, sigma, label = regimes[regime]
    rng = np.random.default_rng(seed)
    dt = 1.0 / 252.0

    end_dt = date(2026, 11, 30)
    b_dates: list[str] = []
    cursor = end_dt
    while len(b_dates) < days:
        if cursor.weekday() < 5:
            b_dates.append(cursor.isoformat())
        cursor -= timedelta(days=1)
    b_dates.reverse()

    prices = [float(initial_spot)]
    for i in range(1, days):
        z = float(rng.standard_normal())
        local_sigma = sigma * (1.45 if (regime == "high_vol_shock" and days // 3 <= i <= 2 * days // 3) else 1.0)
        next_p = prices[-1] * math.exp((mu - 0.5 * local_sigma * local_sigma) * dt + local_sigma * math.sqrt(dt) * z)
        prices.append(round(next_p, 4))

    observations = [PriceObservation(date=d, price=p) for d, p in zip(b_dates, prices, strict=True)]
    csv_lines = ["date,price"] + [f"{o.date},{o.price:.4f}" for o in observations]
    checksum = hashlib.sha256("\n".join(csv_lines).encode("utf-8")).hexdigest()

    return ParsedDataset(
        name=f"synthetic_{regime}_{days}d.csv",
        source_description=(
            f"SYNTHETIC SIMULATION — {label} (GBM, seed={seed}). "
            "Simulated data only; not actual market quotes or exchange history."
        ),
        data_mode="synthetic_demo",
        is_synthetic=True,
        observations=observations,
        row_count=len(observations),
        start_date=observations[0].date,
        end_date=observations[-1].date,
        sha256_checksum=checksum,
        warnings=[
            "SYNTHETIC DEMO DATA: Generated mathematically via Geometric Brownian Motion for research testing only."
        ],
    )


def generate_synthetic_option_chain_dataset(
    spot: float = 100.0,
    rate: float = 0.04,
    dividend_yield: float = 0.015,
    multi_asset: bool = False,
) -> ParsedOptionChainDataset:
    """
    Generate a clearly labelled synthetic option-chain snapshot for surface research demos.
    NEVER presented as real exchange quotes.
    """
    obs_dates = [date(2026, 11, 27), date(2026, 11, 30)] if multi_asset else [date(2026, 11, 30)]
    assets = (
        [("SYNTH_EQ_A", spot, 0.22), ("SYNTH_EQ_B", round(spot * 1.4, 2), 0.28)]
        if multi_asset
        else [("SYNTH_EQ", spot, 0.22)]
    )
    days_list = [55, 128, 274, 456]
    observations: list[OptionChainObservation] = []

    for obs_dt in obs_dates:
        for sym, s_val, base_atm in assets:
            strikes = [round(s_val * m, 2) for m in (0.75, 0.825, 0.90, 0.95, 1.0, 1.05, 1.10, 1.175, 1.25)]
            for d_exp in days_list:
                t = d_exp / 365.0
                exp_iso = (obs_dt + timedelta(days=d_exp)).isoformat()
                fwd = s_val * math.exp((rate - dividend_yield) * t)
                term_vol = base_atm + 0.025 * (1.0 - math.exp(-t))
                for k in strikes:
                    x = math.log(k / fwd)
                    local_vol = max(0.06, term_vol - 0.18 * x / math.sqrt(max(t, 0.1)) + 0.22 * x * x)
                    opt_type: OptionType = "put" if k < fwd else "call"
                    mid = round(
                        price_black_scholes(s_val, k, t, rate, dividend_yield, local_vol, opt_type).price,
                        4,
                    )
                    spread = max(0.02, round(0.015 * mid, 4))
                    bid = round(max(0.0, mid - 0.5 * spread), 4)
                    ask = round(mid + 0.5 * spread, 4)
                    actual_mid = round(0.5 * (bid + ask), 4)
                    observations.append(
                        OptionChainObservation(
                            observation_date=obs_dt.isoformat(),
                            underlying=sym,
                            spot=s_val,
                            strike=k,
                            expiry=exp_iso,
                            maturity_years=t,
                            option_type=opt_type,
                            bid=bid,
                            ask=ask,
                            mid_price=actual_mid,
                            last_price=actual_mid,
                            selected_price=actual_mid,
                            price_source_used="mid",
                            volume=100.0,
                            open_interest=500.0,
                            rate=rate,
                            dividend_yield=dividend_yield,
                        )
                    )

    payload_text = "\n".join(
        f"{o.observation_date},{o.underlying},{o.expiry},{o.strike},{o.option_type},{o.selected_price}"
        for o in observations
    )
    checksum = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()

    return ParsedOptionChainDataset(
        name="synthetic_multi_asset_chain_demo.csv" if multi_asset else "synthetic_option_chain_demo.csv",
        source_description=("SYNTHETIC OPTION CHAIN — Parametric Volatility Skew Demo (not exchange quotes)."),
        data_mode="synthetic_demo",
        is_synthetic=True,
        observations=observations,
        row_count=len(observations),
        start_date=obs_dates[0].isoformat(),
        end_date=obs_dates[-1].isoformat(),
        sha256_checksum=checksum,
        warnings=["SYNTHETIC DEMO DATA: Generated from a parametric BSM skew model for surface calibration testing."],
    )


def extract_option_chain_ivs(rows: list[dict]) -> list[dict]:
    """Attach per-contract BSM implied volatility extraction diagnostics without mutating quote prices."""
    enriched: list[dict] = []
    for r in rows:
        iv_res = solve_implied_volatility(
            market_price=float(r["selected_price"]),
            spot=float(r["spot"]),
            strike=float(r["strike"]),
            time_to_maturity=float(r["maturity_years"]),
            rate=float(r["rate"]),
            dividend_yield=float(r["dividend_yield"]),
            option_type=r["option_type"],
        )
        enriched.append(
            {
                **r,
                "implied_volatility": iv_res.implied_volatility,
                "iv_converged": iv_res.converged,
                "iv_error": iv_res.failure_reason,
            }
        )
    return enriched
