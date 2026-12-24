import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  ArrowUp,
  BarChart3,
  Database,
  RefreshCw,
  Search,
  Wifi,
  WifiOff,
} from 'lucide-react'
import type {
  AnalyzeResponse,
  HealthResponse,
  Market,
  StrategyInfo,
} from '../types/api'
import { formatTimestamp } from '../utils/format'

interface Preset {
  label: string
  ticker: string
  market: Market
}

const PRESETS: Preset[] = [
  { label: 'TCS', ticker: 'TCS', market: 'NSE' },
  { label: 'RELIANCE', ticker: 'RELIANCE', market: 'NSE' },
  { label: 'INFY', ticker: 'INFY', market: 'NSE' },
  { label: 'AAPL', ticker: 'AAPL', market: 'US' },
  { label: 'MSFT', ticker: 'MSFT', market: 'US' },
]

const DEFAULT_TIMEFRAMES = ['5d', '1mo', '3mo', '6mo', '1y', '2y', '5y']

interface AppShellProps {
  health: HealthResponse | null
  healthOnline: boolean
  strategies: StrategyInfo[]
  ticker: string
  market: Market
  timeframe: string
  strategy: string
  forceRefresh: boolean
  loading: boolean
  analysis: AnalyzeResponse | null
  disclaimer: string
  onTickerChange: (val: string) => void
  onMarketChange: (val: Market) => void
  onTimeframeChange: (val: string) => void
  onStrategyChange: (val: string) => void
  onForceRefreshChange: (val: boolean) => void
  onAnalyzeSubmit: () => void
  onPresetClick: (ticker: string, market: Market) => void
  children: ReactNode
}

export function AppShell({
  health,
  healthOnline,
  strategies,
  ticker,
  market,
  timeframe,
  strategy,
  forceRefresh,
  loading,
  analysis,
  disclaimer,
  onTickerChange,
  onMarketChange,
  onTimeframeChange,
  onStrategyChange,
  onForceRefreshChange,
  onAnalyzeSubmit,
  onPresetClick,
  children,
}: AppShellProps) {
  const [showScrollTop, setShowScrollTop] = useState(false)

  useEffect(() => {
    function handleScroll() {
      setShowScrollTop(window.scrollY > 360)
    }
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  function handleFormSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    onAnalyzeSubmit()
  }

  const timeframes = health?.timeframes?.length
    ? health.timeframes
    : DEFAULT_TIMEFRAMES

  return (
    <div className="flex min-h-screen flex-col">
      {/* Sticky Top Header & Control Bar */}
      <header className="sticky top-0 z-30 border-b border-[#242a38] bg-[#0a0c10]/90 backdrop-blur-md">
        <div className="mx-auto max-w-7xl space-y-3 px-4 py-3.5 sm:px-6">
          {/* Title Row + Health + Presets */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-amber-500/40 bg-amber-500/15 text-amber-400">
                <BarChart3 className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-bold tracking-tight text-[#eef1f6] sm:text-lg">
                  Quant Equity Lab
                </h1>
                <p className="text-[11px] text-[#667085]">
                  Deterministic Technical Analysis &amp; Leakage-Free Backtester
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {PRESETS.map((preset) => {
                  const active =
                    ticker.trim().toUpperCase() === preset.ticker &&
                    market === preset.market
                  return (
                    <button
                      key={`${preset.market}-${preset.ticker}`}
                      type="button"
                      onClick={() => onPresetClick(preset.ticker, preset.market)}
                      className={`font-num rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                        active
                          ? 'border-amber-500/60 bg-amber-500/15 text-amber-300'
                          : 'border-[#242a38] bg-[#11141b] text-[#9aa4b5] hover:border-[#323a4d] hover:text-[#eef1f6]'
                      }`}
                    >
                      {preset.label}{' '}
                      <span className="text-[9px] opacity-70">{preset.market}</span>
                    </button>
                  )
                })}
              </div>

              <div
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                  healthOnline
                    ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                    : 'border-rose-500/35 bg-rose-500/10 text-rose-300'
                }`}
                title={
                  health
                    ? `API v${health.version} · ${health.cache_entries} cached dataset(s)`
                    : 'Backend unreachable'
                }
              >
                {healthOnline ? (
                  <Wifi className="h-3 w-3" />
                ) : (
                  <WifiOff className="h-3 w-3" />
                )}
                <span>{healthOnline ? 'API Online' : 'API Offline'}</span>
              </div>
            </div>
          </div>

          {/* Primary Query Form */}
          <form
            onSubmit={handleFormSubmit}
            className="flex flex-wrap items-center gap-2.5"
          >
            <div className="relative min-w-[160px] flex-1 sm:max-w-[210px]">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#667085]" />
              <input
                type="text"
                value={ticker}
                onChange={(e) => onTickerChange(e.target.value)}
                placeholder="Ticker (e.g. TCS, AAPL)"
                aria-label="Ticker symbol"
                className="font-num w-full rounded-lg border border-[#242a38] bg-[#171b24] py-1.5 pl-9 pr-3 text-sm uppercase text-[#eef1f6] placeholder:normal-case placeholder:text-[#667085] focus:border-amber-500/70 focus:outline-none"
              />
            </div>

            <select
              value={market}
              onChange={(e) => onMarketChange(e.target.value as Market)}
              aria-label="Market"
              className="rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            >
              <option value="NSE">NSE (₹)</option>
              <option value="BSE">BSE (₹)</option>
              <option value="US">US ($)</option>
            </select>

            <select
              value={timeframe}
              onChange={(e) => onTimeframeChange(e.target.value)}
              aria-label="Timeframe"
              className="font-num rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            >
              {timeframes.map((tf) => (
                <option key={tf} value={tf}>
                  {tf}
                </option>
              ))}
            </select>

            <select
              value={strategy}
              onChange={(e) => onStrategyChange(e.target.value)}
              aria-label="Strategy"
              className="rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-sm text-[#eef1f6] focus:border-amber-500/70 focus:outline-none"
            >
              {strategies.length === 0 ? (
                <option value="trend_rsi_risk">trend_rsi_risk</option>
              ) : (
                strategies.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name}
                  </option>
                ))
              )}
            </select>

            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#242a38] bg-[#171b24] px-3 py-1.5 text-xs text-[#9aa4b5] transition hover:text-[#eef1f6]">
              <input
                type="checkbox"
                checked={forceRefresh}
                onChange={(e) => onForceRefreshChange(e.target.checked)}
                className="accent-amber-500"
              />
              Force Refresh
            </label>

            <button
              type="submit"
              disabled={loading || !ticker.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-1.5 text-sm font-semibold text-[#0a0c10] transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              {loading ? 'Analyzing…' : 'Analyze'}
            </button>
          </form>

          {/* Metadata Strip */}
          {analysis && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-[#1e2432] pt-2 text-[11px] text-[#9aa4b5]">
              <span>
                Resolved:{' '}
                <strong className="font-num text-[#eef1f6]">
                  {analysis.ticker.symbol}
                </strong>
              </span>
              <span>
                Benchmark:{' '}
                <strong className="font-num text-[#eef1f6]">
                  {analysis.ticker.benchmark_symbol}
                </strong>
              </span>
              <span>
                Currency:{' '}
                <strong className="font-num text-[#eef1f6]">
                  {analysis.ticker.currency}
                </strong>
              </span>
              <span>
                Bars:{' '}
                <strong className="font-num text-[#eef1f6]">
                  {analysis.bar_count}
                </strong>
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-medium ${
                  analysis.cache_hit
                    ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                    : 'border-amber-500/35 bg-amber-500/10 text-amber-300'
                }`}
              >
                <Database className="h-3 w-3" />
                {analysis.cache_hit ? 'Cache Hit' : 'Live Hydrated'}
              </span>
              <span className="font-num text-[#667085]">
                Hydrated: {formatTimestamp(analysis.hydrated_at)}
              </span>
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        {children}
      </main>

      {/* Persistent Disclaimer Footer */}
      <footer className="border-t border-[#242a38] bg-[#0d1016]/90">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-3.5 text-[11px] text-[#667085] sm:px-6">
          <span>{disclaimer}</span>
          <span className="font-num">
            {health ? `stock-lab v${health.version}` : 'Quant Equity Lab'}
          </span>
        </div>
      </footer>

      {/* Scroll-to-Top Button */}
      {showScrollTop && (
        <button
          type="button"
          onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          aria-label="Scroll to top"
          className="fixed bottom-6 right-6 z-40 flex h-10 w-10 items-center justify-center rounded-full border border-[#323a4d] bg-[#171b24]/95 text-amber-400 shadow-lg backdrop-blur transition hover:border-amber-500/60 hover:bg-[#1f2533]"
        >
          <ArrowUp className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}
