import type {
  AnalyzeResponse,
  ApiErrorPayload,
  BacktestRequest,
  BacktestResponse,
  HealthResponse,
  Market,
  NarrativeRequest,
  NarrativeResponse,
  StrategyInfo,
} from '../types/api'

const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL
const API_BASE =
  typeof RAW_BASE_URL === 'string' && RAW_BASE_URL.trim().length > 0
    ? RAW_BASE_URL.trim().replace(/\/+$/, '')
    : ''

export class StockLabApiError extends Error {
  public readonly status: number
  public readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'StockLabApiError'
    this.status = status
    this.code = code
  }
}

function extractError(status: number, payload: unknown): StockLabApiError {
  if (payload && typeof payload === 'object') {
    const typed = payload as ApiErrorPayload
    if (typed.error && typeof typed.error.message === 'string') {
      return new StockLabApiError(
        status,
        typed.error.code || `HTTP_${status}`,
        typed.error.message,
      )
    }
    if (typeof typed.detail === 'string') {
      return new StockLabApiError(status, `HTTP_${status}`, typed.detail)
    }
    if (Array.isArray(typed.detail) && typed.detail.length > 0) {
      const first = typed.detail[0]
      const field = Array.isArray(first.loc) ? first.loc.join('.') : 'request'
      const msg = typeof first.msg === 'string' ? first.msg : 'Validation error'
      return new StockLabApiError(status, 'VALIDATION_ERROR', `${field}: ${msg}`)
    }
  }
  return new StockLabApiError(
    status,
    `HTTP_${status}`,
    `Request failed with HTTP status ${status}.`,
  )
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new StockLabApiError(
      0,
      'NETWORK_ERROR',
      'Unable to reach the Quant Equity Lab backend. Verify uvicorn is running on port 8000.',
    )
  }

  let body: unknown = null
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try {
      body = await response.json()
    } catch {
      body = null
    }
  }

  if (!response.ok) {
    throw extractError(response.status, body)
  }
  return body as T
}

export interface AnalyzeParams {
  ticker: string
  market: Market
  timeframe: string
  strategy: string
  forceRefresh: boolean
}

export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/v1/health')
}

export function getStrategies(): Promise<StrategyInfo[]> {
  return requestJson<StrategyInfo[]>('/api/v1/strategies')
}

export function analyzeEquity(params: AnalyzeParams): Promise<AnalyzeResponse> {
  const query = new URLSearchParams({
    ticker: params.ticker,
    market: params.market,
    timeframe: params.timeframe,
    strategy: params.strategy,
    force_refresh: String(params.forceRefresh),
  })
  return requestJson<AnalyzeResponse>(`/api/v1/analyze?${query.toString()}`)
}

export function runBacktest(payload: BacktestRequest): Promise<BacktestResponse> {
  return requestJson<BacktestResponse>('/api/v1/backtest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function generateNarrative(
  payload: NarrativeRequest,
  apiKey?: string,
): Promise<NarrativeResponse> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  const trimmedKey = apiKey?.trim()
  if (trimmedKey) {
    // Strictly pass user-supplied key via HTTP header; never log or store it.
    headers['X-Gemini-API-Key'] = trimmedKey
  }
  return requestJson<NarrativeResponse>('/api/v1/narrate', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  })
}
