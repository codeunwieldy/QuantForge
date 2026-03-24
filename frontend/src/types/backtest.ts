export interface BacktestConfig {
  start_date: string;
  end_date: string;
  symbols: string[];
  initial_capital: number;
  benchmark_symbol?: string;
  frequency: string;
  start_datetime?: string;
  end_datetime?: string;
  timezone?: string;
  session_start?: string;
  session_end?: string;
  universe_mode?: "static" | "snapshot";
  universe_name?: string;
  data_provider?: "local" | "polygon";
  metadata?: Record<string, unknown>;
  commission_model: "fixed" | "per_share" | "percentage";
  commission_value: number;
  slippage_model: "fixed" | "volume_share" | "spread";
  slippage_value: number;
  max_position_pct: number;
  max_portfolio_heat: number;
  drawdown_halt_threshold: number;
  max_sector_concentration: number;
  allow_short: boolean;
  borrow_rate_bps: number;
}

export interface Backtest {
  id: string;
  user_id: string;
  strategy_id: string;
  snapshot_id: string | null;
  engine: "vectorized" | "event_driven" | "market_replay";
  config: BacktestConfig;
  status: "pending" | "running" | "cancelling" | "completed" | "failed" | "cancelled";
  progress: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  results_path: string | null;
  trace_path: string | null;
  created_at: string;
}

export interface BacktestListItem {
  id: string;
  strategy_id: string;
  engine: string;
  status: string;
  progress: number;
  created_at: string;
  completed_at: string | null;
  strategy_name?: string;
}

export interface EquityCurvePoint {
  date: string;
  timestamp?: string | null;
  equity: number;
  cash?: number;
  invested?: number;
}

export interface TradeRecord {
  trade_id: string;
  symbol: string;
  entry_date: string;
  exit_date: string;
  entry_timestamp?: string | null;
  exit_timestamp?: string | null;
  action: string;
  quantity: number;
  entry_price: number;
  exit_price: number;
  pnl: number;
  pnl_pct: number;
  hold_period: number;
  hold_minutes?: number | null;
  slippage: number;
  commission: number;
  exit_reason?: string | null;
  metadata?: Record<string, unknown>;
}

export interface GateResult {
  gate_name: string;
  passed: boolean;
  reason: string;
  value?: number;
  threshold?: number;
  metadata?: Record<string, unknown>;
}

export interface DecisionTrace {
  trace_id?: string | null;
  date: string;
  timestamp?: string | null;
  session_date?: string | null;
  symbol: string;
  action: string;
  signal_value: number | null;
  gates_passed: number;
  gates_failed: number;
  gates: GateResult[];
  fill_price: number | null;
  indicators: Record<string, number>;
  portfolio_state: Record<string, number>;
  bar_open: number;
  bar_high: number;
  bar_low: number;
  bar_close: number;
  bar_volume: number;
  trace_type?: string;
  metadata?: Record<string, unknown>;
}

export interface IntradayCandidateRecord {
  symbol: string;
  timestamp: string | null;
  session_date: string;
  planned_action: string;
  rank?: number;
  gap_pct?: number;
  close_above_yesterday_high?: boolean;
  gates: Array<{
    name: string;
    passed: boolean;
    reason: string;
    value?: number | null;
    threshold?: number | null;
    metadata?: Record<string, unknown>;
  }>;
  indicators: Record<string, number>;
}

export interface IntradayReplayEvent {
  symbol: string;
  timestamp: string | null;
  session_date: string;
  event_type: string;
  price: number | null;
  quantity: number | null;
  metadata: Record<string, unknown>;
}

export interface IntradayResearch {
  summary: {
    candidate_count: number;
    selected_count: number;
    selection_rate: number;
    first_target_hit_rate: number;
    full_target_hit_rate: number;
    stop_rate: number;
    session_close_rate: number;
    expectancy_by_weekday: Array<{ weekday: string; expectancy: number; count: number }>;
    expectancy_by_regime: Array<{ regime: string; expectancy: number; count: number }>;
  };
  candidate_days: Array<{ session_date: string; candidates: IntradayCandidateRecord[] }>;
  replay_events: IntradayReplayEvent[];
  universe_bias_flags?: Record<string, boolean>;
}

export interface TearSheet {
  total_return: number;
  cagr: number;
  annualized_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  calmar_ratio: number;
  max_drawdown: number;
  max_drawdown_duration_days: number;
  max_drawdown_recovery_days: number | null;
  average_drawdown: number;
  win_rate: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  expectancy: number;
  longest_losing_streak: number;
  beta: number | null;
  alpha: number | null;
  information_ratio: number | null;
  tracking_error: number | null;
  var_95: number;
  var_99: number;
  cvar_95: number;
  skewness: number;
  kurtosis: number;
  tail_ratio: number;
  payoff_ratio: number;
  total_trades: number;
  monthly_returns: Array<{ period: string; return: number }>;
  yearly_returns: Array<{ year: number; return: number }>;
  intraday_research?: IntradayResearch;
  strategy_class_name?: string;
  strategy_parameter_baseline_class?: string;
  strategy_parameters?: Record<string, unknown>;
  strategy_parameter_defaults?: Record<string, unknown>;
  strategy_parameter_changes?: Array<{
    name: string;
    current: unknown;
    default: unknown;
  }>;
}

export interface BacktestResults {
  backtest_id: string;
  metrics: TearSheet;
  equity_curve: EquityCurvePoint[];
  monthly_returns: Array<{ period: string; return: number }>;
  drawdown_series: Array<{ date: string; drawdown: number }>;
}

export interface ExplanationResponse {
  backtest_id: string;
  date: string;
  symbol: string;
  timestamp?: string | null;
  trace_type?: string | null;
  explanation: string;
  action: string;
  gates_summary: Record<string, boolean>;
  cached: boolean;
}

export interface TradeChartCandle {
  symbol: string;
  date?: string;
  timestamp?: string | null;
  session_date?: string | null;
  frequency?: string | null;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface TradeDetailWindow {
  session_start: string;
  session_end: string;
  zoom_start: string;
  zoom_end: string;
  timezone: string;
  frequency: string;
}

export interface TradeOverlayLine {
  id: string;
  label: string;
  value: number;
  color: string;
  style: string;
  source: string;
}

export interface TradeOverlaySeriesPoint {
  time: string;
  value: number;
}

export interface TradeOverlaySeries {
  id: string;
  label: string;
  color: string;
  source: string;
  points: TradeOverlaySeriesPoint[];
}

export interface TradeOverlayZone {
  id: string;
  label: string;
  start_time: string;
  end_time: string;
  lower: number;
  upper: number;
  color: string;
  source: string;
}

export interface TradeOverlayMarker {
  id: string;
  time: string;
  price: number;
  position: string;
  shape: string;
  color: string;
  text: string;
  source: string;
}

export interface TradeOverlayAnnotation {
  id: string;
  time: string;
  price: number;
  title: string;
  body: string;
  anchor: string;
  source: string;
}

export interface TradeOverlayPayload {
  lines: TradeOverlayLine[];
  series: TradeOverlaySeries[];
  zones: TradeOverlayZone[];
  markers: TradeOverlayMarker[];
  annotations: TradeOverlayAnnotation[];
}

export interface TradeChartTooling {
  drawing_tools: string[];
  persistence: string;
}

export interface TradeDetailResponse {
  trade: TradeRecord;
  window: TradeDetailWindow;
  candles: TradeChartCandle[];
  overlays: TradeOverlayPayload;
  tooling: TradeChartTooling;
}

export interface MonteCarloEquityBandPoint {
  date: string;
  observed_equity: number;
  ci_5: number;
  ci_50: number;
  ci_95: number;
}

export interface MonteCarloSamplePathPoint {
  date: string;
  [key: `path_${number}`]: number | string;
}

export interface WalkForwardResult {
  split: number;
  is_start: number;
  is_end: number;
  oos_start: number;
  oos_end: number;
  is_sharpe: number;
  oos_sharpe: number;
  degradation: number;
}

export interface StressTestResult {
  scenario: string;
  total_return: number;
  sharpe_ratio: number;
  max_drawdown: number;
  volatility: number;
}

export interface FactorAnalytics {
  ic_mean: number;
  ic_std: number;
  icir: number;
  ic_hit_rate: number;
  ic_series: Array<{ date: string; ic: number }>;
  quantile_returns: Array<{ quantile: number; avg_return: number; count: number }>;
  quantile_spread: number;
  turnover_rate: number;
  factor_decay: Array<{ horizon: number; ic: number }>;
  cumulative_factor_return: Array<{ date: string; cumulative_return: number }>;
  cross_sectional_breadth: number;
  effective_quantiles: number;
}

export interface RobustnessAnalysis {
  deflated_sharpe_ratio: number;
  dsr_pvalue: number;
  pbo_probability: number;
  pbo_logits: number[];
  monte_carlo_observed_sharpe: number;
  monte_carlo_sharpe_distribution: number[];
  monte_carlo_pvalue: number;
  monte_carlo_probability_negative_sharpe: number;
  monte_carlo_probability_terminal_loss: number;
  monte_carlo_terminal_value_ci_5: number;
  monte_carlo_terminal_value_ci_50: number;
  monte_carlo_terminal_value_ci_95: number;
  monte_carlo_equity_bands: MonteCarloEquityBandPoint[];
  monte_carlo_sample_paths: MonteCarloSamplePathPoint[];
  monte_carlo_terminal_values: number[];
  block_bootstrap_sharpe_distribution: number[];
  block_bootstrap_ci_5: number | null;
  block_bootstrap_ci_50: number | null;
  block_bootstrap_ci_95: number | null;
  walk_forward_results: WalkForwardResult[];
  walk_forward_oos_sharpe: number;
  stress_test_results: StressTestResult[];
  parameter_sensitivity?: Record<string, unknown> | null;
}
