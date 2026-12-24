import { useState } from 'react'
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  FileText,
  KeyRound,
  Sparkles,
} from 'lucide-react'
import { StockLabApiError, generateNarrative } from '../api/client'
import type { AnalyzeResponse, BacktestResult, NarrativeResponse } from '../types/api'

interface BriefDrawerProps {
  analysis: AnalyzeResponse
  backtest: BacktestResult | null
  envLlmConfigured: boolean
}

export function BriefDrawer({
  analysis,
  backtest,
  envLlmConfigured,
}: BriefDrawerProps) {
  const [open, setOpen] = useState(true)
  const [useByok, setUseByok] = useState(false)
  // Kept strictly in React memory; NEVER persisted to storage or logged.
  const [apiKey, setApiKey] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<{ code: string; message: string } | null>(null)
  const [narrative, setNarrative] = useState<NarrativeResponse | null>(null)

  async function handleGenerate(mode: 'deterministic' | 'llm') {
    setLoading(true)
    setError(null)
    try {
      const resp = await generateNarrative(
        {
          analysis,
          backtest,
          mode,
        },
        mode === 'llm' ? apiKey : undefined,
      )
      setNarrative(resp)
    } catch (err) {
      if (err instanceof StockLabApiError) {
        setError({ code: err.code, message: err.message })
      } else {
        setError({
          code: 'NARRATIVE_ERROR',
          message: 'Unable to generate narrative brief.',
        })
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="overflow-hidden rounded-xl border border-[#242a38] bg-[#11141b]">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between px-5 py-3.5 text-left transition-colors hover:bg-[#171b24]/60"
      >
        <div className="flex items-center gap-2.5">
          <FileText className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-[#eef1f6]">
            Research Brief &amp; Narrative Explainer
          </h2>
          {narrative && (
            <span
              className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                narrative.mode_used === 'llm'
                  ? 'border-violet-500/40 bg-violet-500/15 text-violet-300'
                  : 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
              }`}
            >
              {narrative.mode_used === 'llm'
                ? `Gemini LLM (${narrative.model ?? 'custom'})`
                : 'Deterministic'}
            </span>
          )}
        </div>
        {open ? (
          <ChevronUp className="h-4 w-4 text-[#9aa4b5]" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[#9aa4b5]" />
        )}
      </button>

      {open && (
        <div className="space-y-4 border-t border-[#242a38] p-5">
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={loading}
              onClick={() => void handleGenerate('deterministic')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#1c222e] px-3.5 py-2 text-xs font-semibold text-[#eef1f6] ring-1 ring-[#323a4d] transition hover:bg-[#252c3b] disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5 text-emerald-400" />
              Generate Deterministic Brief
            </button>

            <button
              type="button"
              onClick={() => setUseByok((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-semibold transition ${
                useByok
                  ? 'border-violet-500/50 bg-violet-500/15 text-violet-200'
                  : 'border-[#242a38] bg-[#171b24] text-[#9aa4b5] hover:border-[#323a4d] hover:text-[#eef1f6]'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5 text-violet-400" />
              BYOK Gemini Brief
            </button>

            {envLlmConfigured && (
              <span className="text-[11px] text-emerald-300/90">
                Server env key detected
              </span>
            )}
          </div>

          {useByok && (
            <div className="space-y-2.5 rounded-lg border border-violet-500/30 bg-violet-500/5 p-3.5">
              <div className="flex flex-wrap items-center gap-2">
                <KeyRound className="h-4 w-4 shrink-0 text-violet-400" />
                <input
                  type="password"
                  autoComplete="off"
                  placeholder="Optional Gemini API key (memory only)"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  className="font-num min-w-[240px] flex-1 rounded-lg border border-[#323a4d] bg-[#0e1218] px-3 py-1.5 text-xs text-[#eef1f6] placeholder:text-[#667085] focus:border-violet-400 focus:outline-none"
                />
                <button
                  type="button"
                  disabled={loading || (!apiKey.trim() && !envLlmConfigured)}
                  onClick={() => void handleGenerate('llm')}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-violet-500 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {loading ? 'Generating…' : 'Generate LLM Brief'}
                </button>
              </div>
              <p className="text-[11px] text-[#9aa4b5]">
                Your key is kept strictly in React memory (cleared on reload), sent only via
                the <span className="font-num text-[#eef1f6]">X-Gemini-API-Key</span> header
                to the local backend, and never stored or logged. Only computed metrics JSON
                is shared with Gemini.
              </p>
            </div>
          )}

          {error && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <span className="font-num font-semibold text-rose-300">
                  [{error.code}]
                </span>{' '}
                {error.message}
              </div>
            </div>
          )}

          {narrative ? (
            <div className="space-y-3 rounded-lg border border-[#242a38] bg-[#171b24]/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#242a38] pb-2.5">
                <span
                  className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                    narrative.mode_used === 'llm'
                      ? 'border-violet-500/40 bg-violet-500/15 text-violet-300'
                      : 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
                  }`}
                >
                  {narrative.mode_used === 'llm' ? (
                    <>
                      <Sparkles className="h-3 w-3" />
                      Gemini LLM · {narrative.model ?? 'custom'}
                    </>
                  ) : (
                    <>
                      <FileText className="h-3 w-3" />
                      Deterministic
                    </>
                  )}
                </span>
                <span className="font-num text-[10px] text-[#667085]">
                  {analysis.ticker.symbol} · {analysis.timeframe}
                </span>
              </div>

              <p className="text-sm leading-relaxed text-[#eef1f6]">
                {narrative.summary}
              </p>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                    Key Quantitative Points
                  </h4>
                  <ul className="space-y-1.5 text-xs leading-relaxed text-[#c5ccd9]">
                    {narrative.key_points.map((pt, idx) => (
                      <li key={idx} className="flex gap-2">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400/80" />
                        <span>{pt}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                    Risk &amp; Caveat Notes
                  </h4>
                  <ul className="space-y-1.5 text-xs leading-relaxed text-[#c5ccd9]">
                    {narrative.risk_notes.map((note, idx) => (
                      <li key={idx} className="flex gap-2">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400/80" />
                        <span>{note}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          ) : (
            !loading && (
              <p className="text-xs text-[#667085]">
                Click <span className="text-[#eef1f6]">Generate Deterministic Brief</span>{' '}
                for an instant zero-key summary grounded in computed indicators
                {backtest ? ' and backtest metrics' : ''}.
              </p>
            )
          )}
        </div>
      )}
    </section>
  )
}
