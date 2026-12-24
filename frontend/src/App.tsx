import { useCallback, useEffect, useState } from 'react'
import { AlertCircle, BarChart2, LineChart as LineChartIcon } from 'lucide-react'
import {
  StockLabApiError,
  analyzeEquity,
  getHealth,
  getStrategies,
  runBacktest,
} from './api/client'
import { AppShell } from './components/AppShell'
import { BacktestLab } from './components/BacktestLab'
import type { BacktestParams } from './components/BacktestLab'
import { BriefDrawer } from './components/BriefDrawer'
import { SignalOverview } from './components/SignalOverview'
import { AnalysisSkeleton } from './components/Skeletons'
import { TechnicalLab } from './components/TechnicalLab'
import type {
  AnalyzeResponse,
  BacktestResponse,
  HealthResponse,
  Market,
  StrategyInfo,
} from './types/api'

type LabTab = 'technical' | 'backtest'

const DEFAULT_DISCLAIMER =
  'Educational quantitative analysis only. Past backtest performance does not guarantee future results and this output is not financial advice.'

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthOnline, setHealthOnline] = useState(false)
  const [strategies, setStrategies] = useState<StrategyInfo[]>([])

  const [ticker, setTicker] = useState('TCS')
  const [market, setMarket] = useState<Market>('NSE')
  const [timeframe, setTimeframe] = useState('1y')
  const [strategy, setStrategy] = useState('trend_rsi_risk')
  const [forceRefresh, setForceRefresh] = useState(false)

  const [activeTab, setActiveTab] = useState<LabTab>('technical')
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null)
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [backtestResp, setBacktestResp] = useState<BacktestResponse | null>(null)
  const [backtestLoading, setBacktestLoading] = useState(false)
  const [error, setError] = useState<{
    status: number
    code: string
    message: string
  } | null>(null)

  const [btParams, setBtParams] = useState<BacktestParams>({
    initialCapital: 100000,
    transactionCostBps: 10,
    slippageBps: 5,
    includeBenchmark: true,
  })

  const refreshHealth = useCallback(async () => {
    try {
      const [h, s] = await Promise.all([getHealth(), getStrategies()])
      setHealth(h)
      setHealthOnline(true)
      setStrategies(s)
      if (s.length > 0 && !s.some((item) => item.name === strategy)) {
        setStrategy(s[0].name)
      }
    } catch {
      setHealthOnline(false)
    }
  }, [strategy])

  const executeBacktest = useCallback(
    async (
      targetTicker: string,
      targetMarket: Market,
      targetTimeframe: string,
      targetStrategy: string,
      targetParams: BacktestParams,
      refreshFlag: boolean,
    ) => {
      setBacktestLoading(true)
      setError(null)
      try {
        const resp = await runBacktest({
          ticker: targetTicker,
          market: targetMarket,
          timeframe: targetTimeframe,
          strategy: targetStrategy,
          initial_capital: targetParams.initialCapital,
          transaction_cost_bps: targetParams.transactionCostBps,
          slippage_bps: targetParams.slippageBps,
          include_benchmark: targetParams.includeBenchmark,
          force_refresh: refreshFlag,
        })
        setBacktestResp(resp)
      } catch (err) {
        setBacktestResp(null)
        if (err instanceof StockLabApiError) {
          setError({ status: err.status, code: err.code, message: err.message })
        } else {
          setError({
            status: 0,
            code: 'BACKTEST_ERROR',
            message: 'Backtest execution failed unexpectedly.',
          })
        }
      } finally {
        setBacktestLoading(false)
      }
    },
    [],
  )

  const executeAnalyze = useCallback(
    async (
      targetTicker: string,
      targetMarket: Market,
      targetTimeframe: string,
      targetStrategy: string,
      refreshFlag: boolean,
    ) => {
      const cleaned = targetTicker.trim()
      if (!cleaned) return
      setAnalysisLoading(true)
      setError(null)
      try {
        const resp = await analyzeEquity({
          ticker: cleaned,
          market: targetMarket,
          timeframe: targetTimeframe,
          strategy: targetStrategy,
          forceRefresh: refreshFlag,
        })
        setAnalysis(resp)
        setForceRefresh(false)
        setBacktestResp(null)
        void refreshHealth()

        // If user is already viewing the Backtest tab, auto-refresh it seamlessly.
        if (activeTab === 'backtest') {
          void executeBacktest(
            cleaned,
            targetMarket,
            targetTimeframe,
            targetStrategy,
            btParams,
            false,
          )
        }
      } catch (err) {
        setAnalysis(null)
        setBacktestResp(null)
        if (err instanceof StockLabApiError) {
          setError({ status: err.status, code: err.code, message: err.message })
        } else {
          setError({
            status: 0,
            code: 'ANALYSIS_ERROR',
            message: 'Unexpected error while analyzing ticker.',
          })
        }
      } finally {
        setAnalysisLoading(false)
      }
    },
    [activeTab, btParams, executeBacktest, refreshHealth],
  )

  // Initial load of health, strategies, and default TCS analysis.
  useEffect(() => {
    void refreshHealth()
    void executeAnalyze('TCS', 'NSE', '1y', 'trend_rsi_risk', false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Auto-load backtest when switching to the Backtest tab for the active ticker.
  useEffect(() => {
    if (
      activeTab === 'backtest' &&
      analysis &&
      !backtestResp &&
      !backtestLoading
    ) {
      void executeBacktest(
        analysis.ticker.symbol,
        analysis.ticker.market,
        analysis.timeframe,
        analysis.signal.strategy_name,
        btParams,
        false,
      )
    }
  }, [activeTab, analysis, backtestLoading, backtestResp, btParams, executeBacktest])

  function handlePresetClick(presetTicker: string, presetMarket: Market) {
    setTicker(presetTicker)
    setMarket(presetMarket)
    void executeAnalyze(presetTicker, presetMarket, timeframe, strategy, false)
  }

  return (
    <AppShell
      health={health}
      healthOnline={healthOnline}
      strategies={strategies}
      ticker={ticker}
      market={market}
      timeframe={timeframe}
      strategy={strategy}
      forceRefresh={forceRefresh}
      loading={analysisLoading}
      analysis={analysis}
      disclaimer={analysis?.disclaimer ?? DEFAULT_DISCLAIMER}
      onTickerChange={setTicker}
      onMarketChange={setMarket}
      onTimeframeChange={setTimeframe}
      onStrategyChange={setStrategy}
      onForceRefreshChange={setForceRefresh}
      onAnalyzeSubmit={() =>
        void executeAnalyze(ticker, market, timeframe, strategy, forceRefresh)
      }
      onPresetClick={handlePresetClick}
    >
      <div className="space-y-6">
        {/* Structured Error Banner */}
        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3.5 text-sm text-rose-100">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
              <div className="space-y-0.5">
                <p className="font-num text-xs font-semibold uppercase tracking-wide text-rose-300">
                  {error.status > 0 ? `HTTP ${error.status} · ` : ''}
                  {error.code}
                </p>
                <p className="text-sm text-rose-100/95">{error.message}</p>
              </div>
            </div>
          </div>
        )}

        {analysisLoading && <AnalysisSkeleton />}

        {!analysisLoading && analysis && (
          <>
            <SignalOverview analysis={analysis} />

            {/* Tab Bar */}
            <div className="flex flex-wrap items-center gap-2 border-b border-[#242a38] pb-2">
              <button
                type="button"
                onClick={() => setActiveTab('technical')}
                className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  activeTab === 'technical'
                    ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/40'
                    : 'text-[#9aa4b5] hover:bg-[#171b24] hover:text-[#eef1f6]'
                }`}
              >
                <LineChartIcon className="h-4 w-4" />
                Technical &amp; Signal Lab
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('backtest')}
                className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  activeTab === 'backtest'
                    ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/40'
                    : 'text-[#9aa4b5] hover:bg-[#171b24] hover:text-[#eef1f6]'
                }`}
              >
                <BarChart2 className="h-4 w-4" />
                Backtest &amp; Risk Lab
              </button>
            </div>

            {activeTab === 'technical' ? (
              <TechnicalLab analysis={analysis} />
            ) : (
              <BacktestLab
                currency={analysis.ticker.currency}
                params={btParams}
                onParamsChange={setBtParams}
                onRun={() =>
                  void executeBacktest(
                    analysis.ticker.symbol,
                    analysis.ticker.market,
                    analysis.timeframe,
                    analysis.signal.strategy_name,
                    btParams,
                    forceRefresh,
                  )
                }
                loading={backtestLoading}
                response={backtestResp}
              />
            )}

            <BriefDrawer
              key={`${analysis.ticker.symbol}-${analysis.timeframe}-${backtestResp ? 'bt' : 'nobt'}`}
              analysis={analysis}
              backtest={backtestResp?.result ?? null}
              envLlmConfigured={health?.env_llm_configured ?? false}
            />
          </>
        )}

        {!analysisLoading && !analysis && !error && (
          <div className="rounded-xl border border-dashed border-[#2f3749] bg-[#11141b] px-6 py-16 text-center">
            <BarChart2 className="mx-auto mb-3 h-8 w-8 text-[#667085]" />
            <h2 className="text-base font-semibold text-[#eef1f6]">
              Ready to Analyze
            </h2>
            <p className="mt-1 text-sm text-[#9aa4b5]">
              Select a preset ticker above or enter any NSE, BSE, or US symbol.
            </p>
          </div>
        )}
      </div>
    </AppShell>
  )
}

export default App
