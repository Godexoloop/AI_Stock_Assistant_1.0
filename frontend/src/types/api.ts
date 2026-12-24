export type Market = 'NSE' | 'BSE' | 'US'

export type SignalLabel = 'BUY' | 'HOLD' | 'AVOID'

export type TrendLabel = 'UPTREND' | 'DOWNTREND' | 'SIDEWAYS' | 'INSUFFICIENT_DATA'

export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'UNKNOWN'

export type NarrativeMode = 'auto' | 'deterministic' | 'llm'

export interface TickerSpec {
  raw: string
  symbol: string
  market: Market
  benchmark_symbol: string
  currency: string
  is_index: boolean
}

export interface StrategyInfo {
  name: string
  description: string
}

export interface HealthResponse {
  status: string
  version: string
  markets: Market[]
  timeframes: string[]
  strategies: StrategyInfo[]
  cache_entries: number
  env_llm_configured: boolean
}

export interface SignalFactor {
  name: string
  impact: string
  value: number | null
  explanation: string
}

export interface IndicatorPoint {
  date: string
  close: number
  ma_short: number | null
  ma_long: number | null
  rsi_14: number | null
  volume: number
  daily_return: number | null
}

export interface IndicatorSnapshot {
  as_of_date: string
  latest_close: number
  ma_short: number | null
  ma_long: number | null
  ma_short_window: number
  ma_long_window: number
  rsi_14: number | null
  daily_volatility: number | null
  annualized_volatility: number | null
  short_trend: TrendLabel
  warnings: string[]
}

export interface SignalAssessment {
  signal: SignalLabel
  composite_score: number
  trend: TrendLabel
  risk_level: RiskLevel
  strategy_name: string
  factors: SignalFactor[]
  disclaimer: string
}

export interface AnalyzeResponse {
  ticker: TickerSpec
  timeframe: string
  cache_hit: boolean
  hydrated_at: string
  bar_count: number
  snapshot: IndicatorSnapshot
  signal: SignalAssessment
  series: IndicatorPoint[]
  warnings: string[]
  disclaimer: string
}

export interface TradeRecord {
  entry_date: string
  exit_date: string
  entry_price: number
  exit_price: number
  gross_return: number
  net_return: number
  holding_days: number
  is_open: boolean
}

export interface RiskMetrics {
  total_return: number | null
  cagr: number | null
  annualized_volatility: number | null
  sharpe_ratio: number | null
  sortino_ratio: number | null
  max_drawdown: number | null
  max_drawdown_days: number
  calmar_ratio: number | null
  var_95_daily: number | null
  cvar_95_daily: number | null
  beta: number | null
  alpha: number | null
  win_rate: number | null
  profit_factor: number | null
  trade_count: number
  exposure_pct: number
}

export interface EquityPoint {
  date: string
  strategy_equity: number
  buy_hold_equity: number
  benchmark_equity: number | null
  strategy_drawdown: number
  buy_hold_drawdown: number
  position: number
}

export interface BacktestResult {
  ticker: string
  benchmark_symbol: string | null
  strategy_name: string
  timeframe: string
  initial_capital: number
  transaction_cost_bps: number
  slippage_bps: number
  risk_free_rate: number
  strategy_metrics: RiskMetrics
  buy_hold_metrics: RiskMetrics
  benchmark_metrics: RiskMetrics | null
  equity_curve: EquityPoint[]
  trades: TradeRecord[]
  warnings: string[]
}

export interface BacktestRequest {
  ticker: string
  market: Market
  timeframe: string
  strategy: string
  initial_capital: number
  transaction_cost_bps: number
  slippage_bps: number
  risk_free_rate?: number | null
  include_benchmark: boolean
  force_refresh: boolean
}

export interface BacktestResponse {
  cache_hit: boolean
  benchmark_cache_hit: boolean | null
  result: BacktestResult
  disclaimer: string
}

export interface NarrativeRequest {
  analysis: AnalyzeResponse
  backtest: BacktestResult | null
  mode: NarrativeMode
}

export interface NarrativeResponse {
  mode_used: 'deterministic' | 'llm'
  model: string | null
  summary: string
  key_points: string[]
  risk_notes: string[]
  disclaimer: string
}

export interface ApiErrorPayload {
  error?: {
    code: string
    message: string
  }
  detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>
}
