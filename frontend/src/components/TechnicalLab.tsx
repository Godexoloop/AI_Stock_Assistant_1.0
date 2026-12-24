import { Activity } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { AnalyzeResponse } from '../types/api'
import {
  formatCompactVolume,
  formatCurrency,
  formatNumber,
  formatShortDate,
} from '../utils/format'
import { SignalFactorsPanel } from './SignalFactorsPanel'

interface TechnicalLabProps {
  analysis: AnalyzeResponse
}

interface TooltipEntry {
  dataKey?: string | number
  name?: string
  value?: number | string | null
  color?: string
}

interface CustomTooltipProps {
  active?: boolean
  label?: string
  payload?: TooltipEntry[]
  currency?: string
  mode: 'price' | 'volume' | 'rsi'
}

function TechnicalTooltip({
  active,
  label,
  payload,
  currency = '',
  mode,
}: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null
  return (
    <div className="rounded-lg border border-[#323a4d] bg-[#0e1218]/95 px-3 py-2 text-xs shadow-xl backdrop-blur">
      <div className="font-num mb-1.5 border-b border-[#242a38] pb-1 font-medium text-[#eef1f6]">
        {label ?? '—'}
      </div>
      <div className="space-y-1">
        {payload.map((entry, idx) => {
          const rawVal = typeof entry.value === 'number' ? entry.value : null
          const formatted =
            mode === 'price'
              ? formatCurrency(rawVal, currency)
              : mode === 'volume'
                ? formatCompactVolume(rawVal)
                : formatNumber(rawVal, 1)
          return (
            <div key={`${String(entry.dataKey)}-${idx}`} className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 text-[#9aa4b5]">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: entry.color || '#f59e0b' }}
                />
                {entry.name}
              </span>
              <span className="font-num font-medium text-[#eef1f6]">{formatted}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function TechnicalLab({ analysis }: TechnicalLabProps) {
  const { series, snapshot, signal, ticker } = analysis
  const hasAnyRsi = series.some((pt) => pt.rsi_14 !== null)
  const hasMaShort = series.some((pt) => pt.ma_short !== null)
  const hasMaLong = series.some((pt) => pt.ma_long !== null)
  const showPriceDots = series.length <= 20

  return (
    <div className="space-y-5">
      {/* Price + Moving Averages */}
      <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#eef1f6]">
              Adjusted Close &amp; Moving Averages
            </h3>
            <p className="text-xs text-[#9aa4b5]">
              {ticker.symbol} · Split &amp; dividend adjusted · Synchronized crosshair
            </p>
          </div>
          <div className="font-num flex flex-wrap items-center gap-3 text-[11px] text-[#9aa4b5]">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#eef1f6]" />
              Close
            </span>
            {hasMaShort && (
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-sky-400" />
                MA{snapshot.ma_short_window}
              </span>
            )}
            {hasMaLong && (
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-400" />
                MA{snapshot.ma_long_window}
              </span>
            )}
          </div>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={series}
              syncId="tech-lab"
              margin={{ top: 10, right: 20, left: 10, bottom: 8 }}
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
                width={74}
                tickFormatter={(val: number) => `${ticker.currency}${val.toLocaleString('en-US', { maximumFractionDigits: 0 })}`}
                tick={{ fill: '#667085', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                content={<TechnicalTooltip currency={ticker.currency} mode="price" />}
              />
              <Line
                type="linear"
                dataKey="close"
                name="Close"
                stroke="#eef1f6"
                strokeWidth={2}
                dot={showPriceDots ? { r: 3, strokeWidth: 0, fill: '#eef1f6' } : false}
                isAnimationActive={false}
              />
              {hasMaShort && (
                <Line
                  type="linear"
                  dataKey="ma_short"
                  name={`MA${snapshot.ma_short_window}`}
                  stroke="#38bdf8"
                  strokeWidth={1.6}
                  dot={showPriceDots ? { r: 3, strokeWidth: 0, fill: '#38bdf8' } : false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              )}
              {hasMaLong && (
                <Line
                  type="linear"
                  dataKey="ma_long"
                  name={`MA${snapshot.ma_long_window}`}
                  stroke="#f59e0b"
                  strokeWidth={1.6}
                  dot={showPriceDots ? { r: 3, strokeWidth: 0, fill: '#f59e0b' } : false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              )}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Volume */}
      <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
        <h3 className="mb-3 text-sm font-semibold text-[#eef1f6]">Trading Volume</h3>
        <div className="h-40 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={series}
              syncId="tech-lab"
              margin={{ top: 6, right: 20, left: 10, bottom: 8 }}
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
                width={74}
                tickFormatter={(val: number) => formatCompactVolume(val)}
                tick={{ fill: '#667085', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: 'rgba(255, 255, 255, 0.06)' }}
                content={<TechnicalTooltip mode="volume" />}
              />
              <Bar
                dataKey="volume"
                name="Volume"
                fill="#475569"
                radius={[2, 2, 0, 0]}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Wilder RSI-14 */}
      <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#eef1f6]">Wilder RSI-14</h3>
          <span className="font-num text-[11px] text-[#9aa4b5]">
            Oversold &lt; 30 · Overbought &gt; 70
          </span>
        </div>

        {!hasAnyRsi ? (
          <div className="flex h-40 flex-col items-center justify-center rounded-lg border border-dashed border-[#2f3749] bg-[#171b24]/40 px-4 text-center">
            <Activity className="mb-2 h-5 w-5 text-[#667085]" />
            <p className="text-sm font-medium text-[#eef1f6]">
              RSI-14 Unavailable for This Timeframe
            </p>
            <p className="mt-1 max-w-md text-xs text-[#9aa4b5]">
              Wilder smoothed RSI-14 requires at least 15 trading bars ({analysis.bar_count}{' '}
              loaded for <span className="font-num">{analysis.timeframe}</span>). Select{' '}
              <span className="font-num text-amber-300">1mo</span> or longer to inspect RSI momentum.
            </p>
          </div>
        ) : (
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={series}
                syncId="tech-lab"
                margin={{ top: 10, right: 20, left: 10, bottom: 8 }}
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
                  domain={[0, 100]}
                  ticks={[0, 30, 50, 70, 100]}
                  width={74}
                  tick={{ fill: '#667085', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine
                  y={70}
                  stroke="#f43f5e"
                  strokeDasharray="4 4"
                  strokeWidth={1}
                />
                <ReferenceLine
                  y={30}
                  stroke="#10b981"
                  strokeDasharray="4 4"
                  strokeWidth={1}
                />
                <Tooltip content={<TechnicalTooltip mode="rsi" />} />
                <Line
                  type="linear"
                  dataKey="rsi_14"
                  name="RSI-14"
                  stroke="#a78bfa"
                  strokeWidth={1.8}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Why This Signal? */}
      <SignalFactorsPanel signal={signal} />
    </div>
  )
}
