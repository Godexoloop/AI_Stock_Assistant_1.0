import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Minus,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
} from 'lucide-react'
import type { AnalyzeResponse, RiskLevel, SignalLabel, TrendLabel } from '../types/api'
import {
  formatCurrency,
  formatLabel,
  formatNumber,
  formatPercent,
} from '../utils/format'

interface SignalOverviewProps {
  analysis: AnalyzeResponse
}

function signalBadgeClass(signal: SignalLabel): string {
  switch (signal) {
    case 'BUY':
      return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
    case 'AVOID':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
    default:
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300'
  }
}

function riskBadgeClass(risk: RiskLevel): string {
  switch (risk) {
    case 'LOW':
      return 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
    case 'MEDIUM':
      return 'border-amber-500/35 bg-amber-500/10 text-amber-300'
    case 'HIGH':
      return 'border-rose-500/35 bg-rose-500/10 text-rose-300'
    default:
      return 'border-slate-600/50 bg-slate-700/20 text-slate-300'
  }
}

function TrendIcon({ trend }: { trend: TrendLabel }) {
  if (trend === 'UPTREND') {
    return <ArrowUpRight className="h-4 w-4 text-emerald-400" />
  }
  if (trend === 'DOWNTREND') {
    return <ArrowDownRight className="h-4 w-4 text-rose-400" />
  }
  return <Minus className="h-4 w-4 text-slate-400" />
}

function RiskIcon({ risk }: { risk: RiskLevel }) {
  if (risk === 'LOW') return <ShieldCheck className="h-4 w-4 text-emerald-400" />
  if (risk === 'HIGH') return <ShieldAlert className="h-4 w-4 text-rose-400" />
  if (risk === 'MEDIUM') return <ShieldAlert className="h-4 w-4 text-amber-400" />
  return <ShieldQuestion className="h-4 w-4 text-slate-400" />
}

export function SignalOverview({ analysis }: SignalOverviewProps) {
  const { snapshot, signal, ticker, warnings } = analysis

  // Map score from [-3.5, +3.5] onto a [0%, 100%] meter bar.
  const clampedScore = Math.max(-3.5, Math.min(3.5, signal.composite_score))
  const meterPct = ((clampedScore + 3.5) / 7) * 100

  const rsiState =
    snapshot.rsi_14 === null
      ? 'Unavailable'
      : snapshot.rsi_14 > 70
        ? 'Overbought'
        : snapshot.rsi_14 < 30
          ? 'Oversold'
          : 'Neutral'

  return (
    <section className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* Latest Close */}
        <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5 transition-colors hover:border-[#323a4d]">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-[#9aa4b5]">
            <span>Latest Close</span>
            <span className="font-num text-[11px] text-[#667085]">
              {snapshot.as_of_date}
            </span>
          </div>
          <div className="font-num mt-2 text-2xl font-semibold tracking-tight text-[#eef1f6]">
            {formatCurrency(snapshot.latest_close, ticker.currency)}
          </div>
          <div className="mt-2 flex items-center gap-1.5 text-xs text-[#9aa4b5]">
            <TrendIcon trend={snapshot.short_trend} />
            <span>5-bar: {formatLabel(snapshot.short_trend)}</span>
          </div>
        </div>

        {/* Signal Hero & Composite Score Meter */}
        <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5 transition-colors hover:border-[#323a4d]">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-[#9aa4b5]">
            <span>Composite Signal</span>
            <span
              className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${signalBadgeClass(signal.signal)}`}
            >
              {signal.signal}
            </span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="font-num text-2xl font-semibold text-[#eef1f6]">
              {signal.composite_score > 0 ? '+' : ''}
              {formatNumber(signal.composite_score, 2)}
            </span>
            <span className="inline-flex items-center gap-1 text-xs text-[#9aa4b5]">
              <TrendIcon trend={signal.trend} />
              {formatLabel(signal.trend)}
            </span>
          </div>
          <div className="mt-3">
            <div className="relative h-2 w-full overflow-hidden rounded-full bg-[#1d2330]">
              <div className="absolute inset-0 bg-gradient-to-r from-rose-500/60 via-amber-500/50 to-emerald-500/60" />
              <div
                className="absolute top-0 h-full w-1.5 -translate-x-1/2 rounded-full bg-white shadow-[0_0_8px_rgba(255,255,255,0.85)] transition-all duration-300"
                style={{ left: `${meterPct}%` }}
              />
            </div>
            <div className="font-num mt-1 flex justify-between text-[10px] text-[#667085]">
              <span>-3.5</span>
              <span>0.0</span>
              <span>+3.5</span>
            </div>
          </div>
        </div>

        {/* Wilder RSI-14 */}
        <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5 transition-colors hover:border-[#323a4d]">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-[#9aa4b5]">
            <span>Wilder RSI-14</span>
            <Activity className="h-4 w-4 text-violet-400" />
          </div>
          <div className="font-num mt-2 text-2xl font-semibold text-[#eef1f6]">
            {snapshot.rsi_14 === null ? '—' : formatNumber(snapshot.rsi_14, 1)}
          </div>
          <div className="mt-2 flex items-center justify-between text-xs">
            <span
              className={
                rsiState === 'Overbought'
                  ? 'text-rose-400'
                  : rsiState === 'Oversold'
                    ? 'text-emerald-400'
                    : 'text-[#9aa4b5]'
              }
            >
              {rsiState}
            </span>
            <span className="font-num text-[11px] text-[#667085]">
              Bands 30 / 70
            </span>
          </div>
        </div>

        {/* Volatility & Risk */}
        <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5 transition-colors hover:border-[#323a4d]">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-[#9aa4b5]">
            <span>Annualized Vol</span>
            <span
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold ${riskBadgeClass(signal.risk_level)}`}
            >
              <RiskIcon risk={signal.risk_level} />
              {signal.risk_level}
            </span>
          </div>
          <div className="font-num mt-2 text-2xl font-semibold text-[#eef1f6]">
            {formatPercent(snapshot.annualized_volatility)}
          </div>
          <div className="font-num mt-2 text-xs text-[#9aa4b5]">
            Daily σ: {formatPercent(snapshot.daily_volatility)}
          </div>
        </div>
      </div>

      {/* Inline Warnings Banner */}
      {warnings.length > 0 && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div className="space-y-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                Data &amp; Indicator Notices
              </p>
              <ul className="list-inside list-disc space-y-0.5 text-xs text-amber-100/90">
                {warnings.map((warning, idx) => (
                  <li key={`${idx}-${warning}`}>{warning}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
