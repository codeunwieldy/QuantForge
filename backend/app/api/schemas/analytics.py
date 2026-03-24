"""Analytics API schemas."""

from typing import Any, Optional

from pydantic import BaseModel, Field


class TearSheetResponse(BaseModel):
    """Full tear sheet metrics."""
    total_return: float
    cagr: float
    annualized_volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_drawdown: float
    max_drawdown_duration_days: int
    max_drawdown_recovery_days: Optional[int]
    average_drawdown: float
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float
    longest_losing_streak: int
    beta: Optional[float]
    alpha: Optional[float]
    information_ratio: Optional[float]
    tracking_error: Optional[float]
    var_95: float
    var_99: float
    cvar_95: float
    skewness: float
    kurtosis: float
    tail_ratio: float
    payoff_ratio: float
    total_trades: int
    monthly_returns: list[dict[str, Any]]
    yearly_returns: list[dict[str, Any]]


class FactorAnalyticsResponse(BaseModel):
    """Factor analytics results."""
    ic_mean: float
    ic_std: float
    icir: float
    ic_hit_rate: float
    ic_series: list[dict[str, Any]]
    quantile_returns: list[dict[str, Any]]
    quantile_spread: float
    turnover_rate: float
    factor_decay: list[dict[str, Any]]
    cumulative_factor_return: list[dict[str, Any]]
    cross_sectional_breadth: float
    effective_quantiles: int


class ExecutionAnalyticsResponse(BaseModel):
    """Execution quality analytics."""
    avg_slippage_bps: float
    total_commissions: float
    fill_rate: float
    avg_fill_time_bars: float
    slippage_distribution: list[dict[str, Any]]
    fill_rate_by_symbol: dict[str, float]
    volume_participation_rate: float


class RobustnessResponse(BaseModel):
    """Robustness analysis results."""
    deflated_sharpe_ratio: float
    dsr_pvalue: float
    pbo_probability: float
    pbo_logits: list[float]
    monte_carlo_observed_sharpe: float
    monte_carlo_sharpe_distribution: list[float]
    monte_carlo_pvalue: float
    monte_carlo_probability_negative_sharpe: float
    monte_carlo_probability_terminal_loss: float
    monte_carlo_terminal_value_ci_5: float
    monte_carlo_terminal_value_ci_50: float
    monte_carlo_terminal_value_ci_95: float
    monte_carlo_equity_bands: list[dict[str, Any]]
    monte_carlo_sample_paths: list[dict[str, Any]] = Field(default_factory=list)
    monte_carlo_terminal_values: list[float] = Field(default_factory=list)
    block_bootstrap_sharpe_distribution: list[float]
    block_bootstrap_ci_5: Optional[float] = None
    block_bootstrap_ci_50: Optional[float] = None
    block_bootstrap_ci_95: Optional[float] = None
    walk_forward_results: list[dict[str, Any]]
    walk_forward_oos_sharpe: float
    stress_test_results: list[dict[str, Any]] = Field(default_factory=list)
    parameter_sensitivity: Optional[dict[str, Any]] = None


class ExperimentResultResponse(BaseModel):
    """Experiment results."""
    experiment_id: str
    experiment_type: str
    status: str
    config: dict[str, Any]
    results: Optional[dict[str, Any]]
    runs: list[dict[str, Any]] = Field(default_factory=list)
