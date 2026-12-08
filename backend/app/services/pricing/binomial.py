import math
from dataclasses import dataclass

import numpy as np

from app.services.pricing.validation import (
    ExerciseStyle,
    OptionType,
    intrinsic_value,
    validate_contract_inputs,
    validate_exercise_style,
    validate_option_type,
)

MAX_BINOMIAL_STEPS = 5000


@dataclass(frozen=True)
class BinomialResult:
    """Cox-Ross-Rubinstein binomial tree pricing output."""

    price: float
    option_type: OptionType
    exercise_style: ExerciseStyle
    steps: int
    dt: float
    u: float
    d: float
    risk_neutral_prob: float
    early_exercise_nodes: int
    early_exercise_optimal: bool
    intrinsic_value: float
    time_value: float
    tree_delta: float | None
    boundary_case: str | None


def price_binomial_crr(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
    exercise_style: ExerciseStyle = "european",
    steps: int = 200,
) -> BinomialResult:
    """
    Price a European or American option using the Cox-Ross-Rubinstein (CRR) binomial tree.

    u = exp(sigma * sqrt(dt)), d = 1 / u, p = (exp((r - q) * dt) - d) / (u - d)
    """
    opt_type = validate_option_type(option_type)
    style = validate_exercise_style(exercise_style)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)

    if not isinstance(steps, int) or isinstance(steps, bool) or steps < 1:
        raise ValueError(f"steps must be a positive integer (got {steps}).")
    if steps > MAX_BINOMIAL_STEPS:
        raise ValueError(f"steps must not exceed {MAX_BINOMIAL_STEPS} (got {steps}).")

    intrinsic = intrinsic_value(s, k, opt_type)

    if t == 0.0:
        return BinomialResult(
            price=intrinsic,
            option_type=opt_type,
            exercise_style=style,
            steps=steps,
            dt=0.0,
            u=1.0,
            d=1.0,
            risk_neutral_prob=0.5,
            early_exercise_nodes=0,
            early_exercise_optimal=False,
            intrinsic_value=intrinsic,
            time_value=0.0,
            tree_delta=None,
            boundary_case="at_expiry",
        )

    dt = t / steps
    disc = math.exp(-r * dt)

    if sigma == 0.0:
        # Deterministic path with continuous drift (r - q)
        growth = math.exp((r - q) * dt)
        if style == "european":
            s_t = s * math.exp((r - q) * t)
            terminal_payoff = intrinsic_value(s_t, k, opt_type)
            price = math.exp(-r * t) * terminal_payoff
            early_nodes = 0
        else:
            step_times = np.arange(steps + 1, dtype=np.float64)
            s_path = s * np.exp((r - q) * dt * step_times)
            payoffs = np.maximum(s_path - k, 0.0) if opt_type == "call" else np.maximum(k - s_path, 0.0)
            val = float(payoffs[-1])
            early_nodes = 0
            for idx in range(steps - 1, -1, -1):
                cont = disc * val
                intr = float(payoffs[idx])
                if intr > cont + 1e-12:
                    early_nodes += 1
                    val = intr
                else:
                    val = cont
            price = val
        return BinomialResult(
            price=price,
            option_type=opt_type,
            exercise_style=style,
            steps=steps,
            dt=dt,
            u=growth,
            d=growth,
            risk_neutral_prob=1.0,
            early_exercise_nodes=early_nodes,
            early_exercise_optimal=early_nodes > 0,
            intrinsic_value=intrinsic,
            time_value=price - intrinsic,
            tree_delta=None,
            boundary_case="zero_volatility",
        )

    u = math.exp(sigma * math.sqrt(dt))
    d = 1.0 / u
    log_u = sigma * math.sqrt(dt)
    log_s = math.log(s)
    growth = math.exp((r - q) * dt)
    denom = u - d
    if denom <= 0.0:
        raise ValueError("Binomial tree step spacing collapsed (u <= d).")

    p = (growth - d) / denom
    if p < -1e-12 or p > 1.0 + 1e-12:
        raise ValueError(
            f"Risk-neutral probability p={p:.6f} is outside [0, 1]. "
            "Increase steps so |(r - q) * dt| <= sigma * sqrt(dt)."
        )
    p = min(max(p, 0.0), 1.0)
    one_minus_p = 1.0 - p

    # Terminal asset prices for j = 0..steps up moves (log-space prevents power overflow at high N)
    up_moves = np.arange(steps + 1, dtype=np.float64)
    terminal_log_spots = np.clip(log_s + (2.0 * up_moves - steps) * log_u, -700.0, 700.0)
    terminal_spots = np.exp(terminal_log_spots)
    values = np.maximum(terminal_spots - k, 0.0) if opt_type == "call" else np.maximum(k - terminal_spots, 0.0)

    early_nodes = 0
    tree_delta: float | None = None

    for step in range(steps - 1, -1, -1):
        values = disc * (p * values[1:] + one_minus_p * values[:-1])
        if style == "american":
            step_up = np.arange(step + 1, dtype=np.float64)
            step_log_spots = np.clip(log_s + (2.0 * step_up - step) * log_u, -700.0, 700.0)
            spots_at_step = np.exp(step_log_spots)
            if opt_type == "call":
                step_intrinsic = np.maximum(spots_at_step - k, 0.0)
            else:
                step_intrinsic = np.maximum(k - spots_at_step, 0.0)
            exercise_mask = step_intrinsic > values + 1e-12
            if np.any(exercise_mask):
                early_nodes += int(np.sum(exercise_mask))
                values = np.maximum(values, step_intrinsic)
        if step == 1:
            s_up = s * u
            s_down = s * d
            tree_delta = float((values[1] - values[0]) / (s_up - s_down))

    price = float(values[0])
    return BinomialResult(
        price=price,
        option_type=opt_type,
        exercise_style=style,
        steps=steps,
        dt=dt,
        u=u,
        d=d,
        risk_neutral_prob=p,
        early_exercise_nodes=early_nodes,
        early_exercise_optimal=early_nodes > 0,
        intrinsic_value=intrinsic,
        time_value=price - intrinsic,
        tree_delta=tree_delta,
        boundary_case=None,
    )
