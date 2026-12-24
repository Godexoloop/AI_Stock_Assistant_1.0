import { AlertTriangle, Play, ReceiptText } from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { BacktestResponse, RiskMetrics } from '../types/api'
import {
  formatCurrency,
  formatNumber,
  formatPercent,
  formatShortDate,
  formatSignedPercent,
} from '../utils/format'
import { BacktestSkeleton } from './Skeletons'

export interface BacktestParams {
  initialCapital: number
  transactionCostBps: number
  slippageBps: number
  includeBenchmark: boolean
}

interface BacktestLabProps {
  currency: string
  params: BacktestParams
  onParamsChange: (next: BacktestParams) => void
  onRun: () => void
  loading: boolean
  response: BacktestResponse | null
}

interface TooltipEntry {
  dataKey?: string | number
  name?: string
  value?: number | string | null
  color?: string
}

function ChartTooltip({
  active,
  label,
  payload,
  currency = '',
  isPercent = false,
}: {
  active?: boolean
  label?: string
  payload?: TooltipEntry[]
  currency?: string
  isPercent?: boolean
}) {
  if (!active || !payload || payload.length === 0) return null
  return (
    <div className="rounded-lg border border-[#323a4d] bg-[#0e1218]/95 px-3 py-2 text-xs shadow-xl backdrop-blur">
      <div className="font-num mb-1.5 border-b border-[#242a38] pb-1 font-medium text-[#eef1f6]">
        {label ?? '—'}
      </div>
      <div className="space-y-1">
        {payload.map((entry, idx) => {
          const val = typeof entry.value === 'number' ? entry.value : null
          return (
            <div key={`${String(entry.dataKey)}-${idx}`} className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 text-[#9aa4b5]">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: entry.color || '#f59e0b' }}
                />
                {entry.name}
              </span>
              <span className="font-num font-medium text-[#eef1f6]">
                {isPercent ? formatPercent(val) : formatCurrency(val, currency, 0)}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

interface MetricRow {
  label: string
  render: (m: RiskMetrics) => string
  colorize?: (m: RiskMetrics) => string
}

const METRIC_ROWS: MetricRow[] = [
  {
    label: 'Total Return',
    render: (m) => formatSignedPercent(m.total_return),
    colorize: (m) =>
      m.total_return === null ? 'text-[#667085]' : m.total_return >= 0 ? 'text-emerald-400' : 'text-rose-400',
  },
  {
    label: 'CAGR',
    render: (m) => formatSignedPercent(m.cagr),
    colorize: (m) =>
      m.cagr === null ? 'text-[#667085]' : m.cagr >= 0 ? 'text-emerald-400' : 'text-rose-400',
  },
  { label: 'Annualized Volatility', render: (m) => formatPercent(m.annualized_volatility) },
  { label: 'Sharpe Ratio', render: (m) => formatNumber(m.sharpe_ratio, 2) },
  { label: 'Sortino Ratio', render: (m) => formatNumber(m.sortino_ratio, 2) },
  {
    label: 'Max Drawdown',
    render: (m) =>
      m.max_drawdown === null
        ? '—'
        : `${formatPercent(m.max_drawdown)} (${m.max_drawdown_days}d)`,
    colorize: (m) => (m.max_drawdown !== null && m.max_drawdown < 0 ? 'text-rose-400' : 'text-[#eef1f6]'),
  },
  { label: 'Calmar Ratio', render: (m) => formatNumber(m.calmar_ratio, 2) },
  { label: '95% Daily VaR', render: (m) => formatPercent(m.var_95_daily) },
  { label: '95% Daily CVaR', render: (m) => formatPercent(m.cvar_95_daily) },
  { label: 'Beta (vs Benchmark)', render: (m) => formatNumber(m.beta, 2) },
  {
    label: 'Alpha (Annualized)',
    render: (m) => formatSignedPercent(m.alpha),
    colorize: (m) =>
      m.alpha === null ? 'text-[#667085]' : m.alpha >= 0 ? 'text-emerald-400' : 'text-rose-400',
  },
  { label: 'Win Rate', render: (m) => formatPercent(m.win_rate) },
  { label: 'Profit Factor', render: (m) => formatNumber(m.profit_factor, 2) },
  { label: 'Trade Count', render: (m) => String(m.trade_count) },
  { label: 'Market Exposure', render: (m) => `${m.exposure_pct.toFixed(1)}%` },
]

export function BacktestLab({
  currency,
  params,
  onParamsChange,
  onRun,
  loading,
  response,
}: BacktestLabProps) {
  const result = response?.result ?? null
  const hasBenchmark = result?.benchmark_metrics !== null && result?.benchmark_metrics !== undefined
  const hasBenchmarkCurve =
    result?.equity_curve.some((pt) => pt.benchmark_equity !== null) ?? false

  return (
    <div className="space-y-5">
      {/* Parameter Control Bar */}
      <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs text-[#9aa4b5]">
            <span>Initial Capital ({currency})</span>
            <input
              type="number"
              min={1000}
              step={10000}
              value={params.initialCapital}
              onChange={(e) =>
                onParamsChange({
                  ...params,
                  initialCapital: Math.max(1, Number(e.target.value) || 100000),
                })
              }
              className="font-num w-36 rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[#9aa4b5]">
            <span>Cost (bps)</span>
            <input
              type="number"
              min={0}
              max={500}
              step={1}
              value={params.transactionCostBps}
              onChange={(e) =>
                onParamsChange({
                  ...params,
                  transactionCostBps: Math.min(500, Math.max(0, Number(e.target.value) || 0)),
                })
              }
              className="font-num w-24 rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-[#9aa4b5]">
            <span>Slippage (bps)</span>
            <input
              type="number"
              min={0}
              max={500}
              step={1}
              value={params.slippageBps}
              onChange={(e) =>
                onParamsChange({
                  ...params,
                  slippageBps: Math.min(500, Math.max(0, Number(e.target.value) || 0)),
                })
              }
              className="font-num w-24 rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            />
          </label>
          <label className="mb-1 flex cursor-pointer items-center gap-2 rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-xs text-[#eef1f6]">
            <input
              type="checkbox"
              checked={params.includeBenchmark}
              onChange={(e) =>
                onParamsChange({ ...params, includeBenchmark: e.target.checked })
              }
              className="accent-amber-500"
            />
            Include Benchmark
          </label>
          <button
            type="button"
            onClick={onRun}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-1.5 text-sm font-semibold text-[#0a0c10] transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? 'Running…' : 'Run Backtest'}
          </button>
          {result && (
            <span className="font-num ml-auto text-[11px] text-[#667085]">
              Rf: {(result.risk_free_rate * 100).toFixed(2)}% · Lag: t→t+1 (no lookahead)
            </span>
          )}
        </div>
      </div>

      {loading && <BacktestSkeleton />}

      {!loading && result && (
        <>
          {result.warnings.length > 0 && (
            <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-xs text-amber-100/90">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <ul className="list-inside list-disc space-y-0.5">
                  {result.warnings.map((w, idx) => (
                    <li key={`${idx}-${w}`}>{w}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {/* Equity Curve */}
          <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-[#eef1f6]">
                  Portfolio Equity Curve
                </h3>
                <p className="text-xs text-[#9aa4b5]">
                  Net of {result.transaction_cost_bps.toFixed(1)} bps cost +{' '}
                  {result.slippage_bps.toFixed(1)} bps slippage per side
                </p>
              </div>
              <div className="font-num flex flex-wrap items-center gap-3 text-[11px] text-[#9aa4b5]">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-amber-400" />
                  Strategy
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-sky-400" />
                  Buy &amp; Hold
                </span>
                {hasBenchmarkCurve && (
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-slate-400" />
                    Benchmark ({result.benchmark_symbol ?? '—'})
                  </span>
                )}
              </div>
            </div>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={result.equity_curve}
                  syncId="backtest-lab"
                  margin={{ top: 10, right: 20, left: 12, bottom: 8 }}
                >
                  <CartesianGrid stroke="#1e2432" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatShortDate}
                    tick={{ fill: '#667085', fontSize: 11 }}
                    axisLine={{ stroke: '#242a38' }}
                    tickLine={false}
                    minTickGap={36}
                  />
                  <YAxis
                    domain={['auto', 'auto']}
                    width={84}
                    tickFormatter={(val: number) =>
                      `${currency}${Math.round(val).toLocaleString('en-US')}`
                    }
                    tick={{ fill: '#667085', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<ChartTooltip currency={currency} />} />
                  <Line
                    type="monotone"
                    dataKey="strategy_equity"
                    name="Strategy"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="buy_hold_equity"
                    name="Buy & Hold"
                    stroke="#38bdf8"
                    strokeWidth={1.6}
                    dot={false}
                    isAnimationActive={false}
                  />
                  {hasBenchmarkCurve && (
                    <Line
                      type="monotone"
                      dataKey="benchmark_equity"
                      name={`Benchmark (${result.benchmark_symbol ?? ''})`}
                      stroke="#94a3b8"
                      strokeWidth={1.4}
                      strokeDasharray="4 4"
                      dot={false}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Underwater Drawdown Chart */}
          <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
            <h3 className="mb-3 text-sm font-semibold text-[#eef1f6]">
              Underwater Drawdown (%)
            </h3>
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={result.equity_curve}
                  syncId="backtest-lab"
                  margin={{ top: 8, right: 20, left: 12, bottom: 8 }}
                >
                  <CartesianGrid stroke="#1e2432" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatShortDate}
                    tick={{ fill: '#667085', fontSize: 11 }}
                    axisLine={{ stroke: '#242a38' }}
                    tickLine={false}
                    minTickGap={36}
                  />
                  <YAxis
                    width={72}
                    tickFormatter={(val: number) => `${(val * 100).toFixed(0)}%`}
                    tick={{ fill: '#667085', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <ReferenceLine y={0} stroke="#323a4d" />
                  <Tooltip content={<ChartTooltip isPercent />} />
                  <Area
                    type="monotone"
                    dataKey="buy_hold_drawdown"
                    name="Buy & Hold DD"
                    stroke="#38bdf8"
                    fill="#38bdf8"
                    fillOpacity={0.1}
                    strokeWidth={1.3}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="strategy_drawdown"
                    name="Strategy DD"
                    stroke="#f43f5e"
                    fill="#f43f5e"
                    fillOpacity={0.18}
                    strokeWidth={1.6}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Side-by-Side Risk Diagnostics Table */}
          <div className="overflow-hidden rounded-xl border border-[#242a38] bg-[#11141b]">
            <div className="border-b border-[#242a38] px-5 py-3.5">
              <h3 className="text-sm font-semibold text-[#eef1f6]">
                Side-by-Side Risk Diagnostics
              </h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#171b24] text-xs uppercase tracking-wider text-[#9aa4b5]">
                  <tr>
                    <th className="px-5 py-3 font-medium">Metric</th>
                    <th className="px-5 py-3 text-right font-medium text-amber-300">
                      Strategy
                    </th>
                    <th className="px-5 py-3 text-right font-medium text-sky-300">
                      Buy &amp; Hold
                    </th>
                    {hasBenchmark && (
                      <th className="px-5 py-3 text-right font-medium text-slate-300">
                        Benchmark ({result.benchmark_symbol ?? '—'})
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1e2432] text-xs">
                  {METRIC_ROWS.map((row) => (
                    <tr
                      key={row.label}
                      className="transition-colors hover:bg-[#171b24]/60"
                    >
                      <td className="px-5 py-2.5 text-[#9aa4b5]">{row.label}</td>
                      <td
                        className={`font-num px-5 py-2.5 text-right font-medium ${row.colorize ? row.colorize(result.strategy_metrics) : 'text-[#eef1f6]'}`}
                      >
                        {row.render(result.strategy_metrics)}
                      </td>
                      <td
                        className={`font-num px-5 py-2.5 text-right ${row.colorize ? row.colorize(result.buy_hold_metrics) : 'text-[#eef1f6]'}`}
                      >
                        {row.render(result.buy_hold_metrics)}
                      </td>
                      {hasBenchmark && result.benchmark_metrics && (
                        <td
                          className={`font-num px-5 py-2.5 text-right ${row.colorize ? row.colorize(result.benchmark_metrics) : 'text-[#9aa4b5]'}`}
                        >
                          {row.render(result.benchmark_metrics)}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Trade Log Table */}
          <div className="overflow-hidden rounded-xl border border-[#242a38] bg-[#11141b]">
            <div className="flex items-center justify-between border-b border-[#242a38] px-5 py-3.5">
              <div className="flex items-center gap-2">
                <ReceiptText className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-[#eef1f6]">
                  Trade Log ({result.trades.length})
                </h3>
              </div>
              <span className="font-num text-[11px] text-[#667085]">
                Round-trip net of costs
              </span>
            </div>

            {result.trades.length === 0 ? (
              <div className="px-5 py-10 text-center text-xs text-[#9aa4b5]">
                No trades were executed during this window under the active strategy
                parameters and risk gates.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#171b24] uppercase tracking-wider text-[#9aa4b5]">
                    <tr>
                      <th className="px-5 py-3 font-medium">Entry Date</th>
                      <th className="px-5 py-3 font-medium">Exit Date</th>
                      <th className="px-5 py-3 text-right font-medium">Entry Price</th>
                      <th className="px-5 py-3 text-right font-medium">Exit Price</th>
                      <th className="px-5 py-3 text-right font-medium">Gross Return</th>
                      <th className="px-5 py-3 text-right font-medium">Net Return</th>
                      <th className="px-5 py-3 text-right font-medium">Holding</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1e2432]">
                    {result.trades.map((trade, idx) => (
                      <tr
                        key={`${trade.entry_date}-${trade.exit_date}-${idx}`}
                        className="transition-colors hover:bg-[#171b24]/60"
                      >
                        <td className="font-num px-5 py-2.5 text-[#eef1f6]">
                          {trade.entry_date}
                        </td>
                        <td className="font-num px-5 py-2.5 text-[#eef1f6]">
                          <span className="inline-flex items-center gap-2">
                            {trade.exit_date}
                            {trade.is_open && (
                              <span className="rounded border border-amber-500/40 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-amber-300">
                                Open MTM
                              </span>
                            )}
                          </span>
                        </td>
                        <td className="font-num px-5 py-2.5 text-right text-[#9aa4b5]">
                          {formatCurrency(trade.entry_price, currency)}
                        </td>
                        <td className="font-num px-5 py-2.5 text-right text-[#9aa4b5]">
                          {formatCurrency(trade.exit_price, currency)}
                        </td>
                        <td
                          className={`font-num px-5 py-2.5 text-right ${trade.gross_return >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}
                        >
                          {formatSignedPercent(trade.gross_return)}
                        </td>
                        <td
                          className={`font-num px-5 py-2.5 text-right font-semibold ${trade.net_return >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}
                        >
                          {formatSignedPercent(trade.net_return)}
                        </td>
                        <td className="font-num px-5 py-2.5 text-right text-[#9aa4b5]">
                          {trade.holding_days}d
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
