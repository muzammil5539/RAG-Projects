/**
 * Typed API client — wraps fetch with auth headers and JSON parsing.
 * Token is read from auth store memory first, then localStorage fallback.
 */

import { useAuthStore } from '@/store/auth'

const API_BASE =
  typeof window !== 'undefined'
    ? `${process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8001'}/api/v1`
    : `${process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8001'}/api/v1`

// ── Types ─────────────────────────────────────────────────────────────────────

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
}

export interface UserOut {
  id: string
  email: string
  role: string
  organization_id: string | null
  created_at: string
}

export interface DocumentOut {
  id: string
  title: string
  source_type: 'upload' | 'url'
  mime_type: string
  byte_size: number
  status: 'pending' | 'processing' | 'ready' | 'failed'
  pii_detected: boolean
  pii_types: string[] | null
  token_count: number | null
  chunk_count: number | null
  created_at: string
  purge_after: string
}

export interface DocumentListResponse {
  items: DocumentOut[]
  next_cursor: string | null
}

export interface SummaryOut {
  id: string
  document_id: string
  strategy: string
  model_primary: string
  model_final: string
  length: string
  routing_decision: Record<string, unknown> | null
  content_md: string | null
  structured: Record<string, unknown> | null
  token_in: number
  token_out: number
  cost_usd: number
  latency_ms: number | null
  status: 'pending' | 'running' | 'completed' | 'failed'
  created_at: string
}

export interface CreateSummaryRequest {
  strategy?: 'auto' | 'stuff' | 'map_reduce' | 'refine' | 'recursive'
  length?: 'short' | 'medium' | 'long'
  model?: string | null
  focus?: string | null
  custom_words?: number | null
}

export interface UsageResponse {
  date: string
  requests: number
  tokens: number
  cost_usd: number
  requests_limit: number
  cost_limit_usd: number
}

export interface ApiError {
  detail: string
}

// ── Fetch helper ──────────────────────────────────────────────────────────────

function getToken(): string | null {
  if (typeof window === 'undefined') return null
  const memoryToken = useAuthStore.getState().accessToken
  if (memoryToken) return memoryToken
  try {
    const raw = localStorage.getItem('auth')
    if (!raw) return null
    const parsed = JSON.parse(raw) as { state?: { accessToken?: string } }
    return parsed?.state?.accessToken ?? null
  } catch {
    return null
  }
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getToken()

  const isFormData = options.body instanceof FormData
  const headers: Record<string, string> = {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers as Record<string, string>),
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  })

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error((body as ApiError).detail ?? res.statusText)
  }

  if (res.status === 204) return undefined as T
  return res.json()
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export const auth = {
  register: (email: string, password: string) =>
    apiFetch<UserOut>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  login: (email: string, password: string) =>
    apiFetch<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  refresh: (refreshToken: string) =>
    apiFetch<TokenResponse>('/auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
}

// ── Documents ─────────────────────────────────────────────────────────────────

export const documents = {
  list: (limit = 50, offset = 0) =>
    apiFetch<DocumentListResponse>(`/documents?limit=${limit}&offset=${offset}`),

  get: (id: string) => apiFetch<DocumentOut>(`/documents/${id}`),

  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch<DocumentOut>('/documents', { method: 'POST', body: form })
  },

  ingestUrl: (url: string, title?: string) =>
    apiFetch<DocumentOut>('/documents/url', {
      method: 'POST',
      body: JSON.stringify({ url, title }),
    }),

  delete: (id: string) =>
    apiFetch<void>(`/documents/${id}`, { method: 'DELETE' }),
}

// ── Summaries ─────────────────────────────────────────────────────────────────

export const summaries = {
  create: (docId: string, body: CreateSummaryRequest) =>
    apiFetch<SummaryOut>(`/documents/${docId}/summaries`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  get: (docId: string, summaryId: string) =>
    apiFetch<SummaryOut>(`/documents/${docId}/summaries/${summaryId}`),

  streamUrl: (docId: string, summaryId: string) =>
    `${API_BASE}/documents/${docId}/summaries/${summaryId}/stream`,
}

// ── Usage ─────────────────────────────────────────────────────────────────────

export const usage = {
  get: () => apiFetch<UsageResponse>('/usage'),
}
