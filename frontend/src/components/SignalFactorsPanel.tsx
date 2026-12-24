import { Info } from 'lucide-react'
import type { SignalAssessment, SignalFactor } from '../types/api'
import {
  formatNumber,
  formatPercent,
  formatSignedPercent,
} from '../utils/format'

interface SignalFactorsPanelProps {
  signal: SignalAssessment
}

function formatFactorValue(factor: SignalFactor): string {
  if (factor.value === null) return '—'
  const name = factor.name.toLowerCase()
  if (name.includes('ma trend') || name.includes('spread')) {
    return formatSignedPercent(factor.value, 1)
  }
  if (name.includes('volatility')) {
    return formatPercent(factor.value, 1)
  }
  if (name.includes('rsi')) {
    return formatNumber(factor.value, 1)
  }
  if (name.includes('momentum') || name.includes('gate') || name.includes('score')) {
    const prefix = factor.value > 0 ? '+' : ''
    return `${prefix}${formatNumber(factor.value, 2)}`
  }
  return formatNumber(factor.value, 2)
}

function impactBadgeClass(impact: string): string {
  const norm = impact.toLowerCase()
  if (norm === 'bullish') {
    return 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
  }
  if (norm === 'bearish') {
    return 'border-rose-500/35 bg-rose-500/12 text-rose-300'
  }
  if (norm === 'caution') {
    return 'border-amber-500/35 bg-amber-500/12 text-amber-300'
  }
  return 'border-slate-600/45 bg-slate-700/20 text-slate-300'
}

export function SignalFactorsPanel({ signal }: SignalFactorsPanelProps) {
  return (
    <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Info className="h-4 w-4 text-amber-400" />
          <h3 className="text-sm font-semibold text-[#eef1f6]">
            Why This Signal?
          </h3>
        </div>
        <span className="font-num rounded-md border border-[#242a38] bg-[#171b24] px-2.5 py-0.5 text-[11px] text-[#9aa4b5]">
          {signal.strategy_name}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {signal.factors.map((factor, idx) => (
          <div
            key={`${factor.name}-${idx}`}
            className="rounded-lg border border-[#242a38] bg-[#171b24]/70 p-3.5 transition-colors hover:border-[#323a4d]"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[#eef1f6]">
                {factor.name}
              </span>
              <div className="flex items-center gap-2">
                <span className="font-num text-xs text-[#9aa4b5]">
                  {formatFactorValue(factor)}
                </span>
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${impactBadgeClass(factor.impact)}`}
                >
                  {factor.impact}
                </span>
              </div>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[#9aa4b5]">
              {factor.explanation}
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}
