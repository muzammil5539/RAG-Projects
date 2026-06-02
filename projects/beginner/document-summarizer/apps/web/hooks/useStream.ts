'use client'

import { useCallback, useRef, useState } from 'react'
import { useAuthStore } from '@/store/auth'
import { summaries } from '@/lib/api'

// ── Event shapes from the backend SSE stream ──────────────────────────────────

interface SseStatusEvent {
  status: string
  routing?: Record<string, unknown>
  summary_id?: string
  error?: string
}

interface SseDeltaEvent {
  delta: string
}

type SseEvent = SseStatusEvent | SseDeltaEvent

function isDelta(e: SseEvent): e is SseDeltaEvent {
  return 'delta' in e
}

// ── Hook ──────────────────────────────────────────────────────────────────────

export type StreamStatus = 'idle' | 'connecting' | 'streaming' | 'completed' | 'failed' | 'timeout'

interface UseStreamResult {
  content: string
  status: StreamStatus
  error: string | null
  routing: Record<string, unknown> | null
  start: (docId: string, summaryId: string) => void
  reset: () => void
}

export function useStream(): UseStreamResult {
  const [content, setContent] = useState('')
  const [status, setStatus] = useState<StreamStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const [routing, setRouting] = useState<Record<string, unknown> | null>(null)
  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null)
  const token = useAuthStore((s) => s.accessToken)

  const reset = useCallback(() => {
    readerRef.current?.cancel()
    readerRef.current = null
    setContent('')
    setStatus('idle')
    setError(null)
    setRouting(null)
  }, [])

  const start = useCallback(
    async (docId: string, summaryId: string) => {
      reset()
      setStatus('connecting')

      const url = summaries.streamUrl(docId, summaryId)

      try {
        const res = await fetch(url, {
          headers: { Authorization: `Bearer ${token ?? ''}` },
        })

        if (!res.ok || !res.body) {
          setStatus('failed')
          setError(`HTTP ${res.status}`)
          return
        }

        setStatus('streaming')
        const reader = res.body.getReader()
        readerRef.current = reader
        const decoder = new TextDecoder()
        let buffer = ''

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() ?? ''

          for (const line of lines) {
            if (!line.startsWith('data: ')) continue
            const data = line.slice(6).trim()

            if (data === '[DONE]') {
              setStatus('completed')
              return
            }

            try {
              const event = JSON.parse(data) as SseEvent
              if (isDelta(event)) {
                setContent((prev) => prev + event.delta)
              } else {
                if (event.routing) setRouting(event.routing)
                if (event.status === 'completed') setStatus('completed')
                if (event.status === 'failed') {
                  setStatus('failed')
                  setError(event.error ?? 'Summarization failed')
                }
                if (event.status === 'timeout') {
                  setStatus('timeout')
                  setError('Stream timed out after 5 minutes')
                }
                if (event.status === 'done') setStatus('completed')
              }
            } catch {
              // malformed SSE line — skip
            }
          }
        }

        setStatus('completed')
      } catch (err) {
        setStatus('failed')
        setError(err instanceof Error ? err.message : 'Stream error')
      }
    },
    [token, reset],
  )

  return { content, status, error, routing, start, reset }
}
