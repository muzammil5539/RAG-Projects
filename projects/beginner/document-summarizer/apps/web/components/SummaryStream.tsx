'use client'

import { useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Loader2, CheckCircle, XCircle, Clock, Zap } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useStream, type StreamStatus } from '@/hooks/useStream'
import { formatCost } from '@/lib/utils'
import type { SummaryOut } from '@/lib/api'

const STATUS_ICON: Record<StreamStatus, React.ReactNode> = {
  idle: <Clock className="h-4 w-4" />,
  connecting: <Loader2 className="h-4 w-4 animate-spin" />,
  streaming: <Loader2 className="h-4 w-4 animate-spin" />,
  completed: <CheckCircle className="h-4 w-4 text-green-600" />,
  failed: <XCircle className="h-4 w-4 text-destructive" />,
  timeout: <XCircle className="h-4 w-4 text-yellow-600" />,
}

interface SummaryStreamProps {
  summary: SummaryOut
  autoStart?: boolean
}

export function SummaryStream({ summary, autoStart = false }: SummaryStreamProps) {
  const { content, status, error, routing, start, reset } = useStream()

  useEffect(() => {
    if (autoStart && (summary.status === 'pending' || summary.status === 'running')) {
      start(summary.document_id, summary.id)
    }
    return () => reset()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [summary.id])

  const displayContent = content || summary.content_md || ''
  const isLive = status === 'streaming' || status === 'connecting'
  const effectiveRouting = routing ?? (summary.routing_decision as Record<string, unknown> | null)

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Meta bar */}
      <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <div className="flex items-center gap-1.5">
          {STATUS_ICON[status]}
          <span className="capitalize">{status}</span>
        </div>
        <span>·</span>
        <Badge variant="secondary">{summary.strategy}</Badge>
        <Badge variant="outline">{summary.length}</Badge>
        <span>·</span>
        <span>{summary.model_primary}</span>
        {summary.cost_usd > 0 && (
          <>
            <span>·</span>
            <span className="flex items-center gap-1">
              <Zap className="h-3 w-3" />
              {formatCost(summary.cost_usd)}
            </span>
          </>
        )}
        {summary.latency_ms && (
          <>
            <span>·</span>
            <span>{(summary.latency_ms / 1000).toFixed(1)}s</span>
          </>
        )}
      </div>

      {/* Routing decision */}
      {effectiveRouting && (
        <Card className="border-dashed">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm text-muted-foreground">Routing Decision</CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3 text-sm space-y-1">
            <div>
              <strong>Strategy:</strong>{' '}
              <Badge variant="info">{String(effectiveRouting.chosen_strategy)}</Badge>
            </div>
            {!!effectiveRouting.reason && (
              <div className="text-muted-foreground">{String(effectiveRouting.reason)}</div>
            )}
            {!!effectiveRouting.total_tokens && (
              <div>
                <strong>Total tokens:</strong>{' '}
                {Number(effectiveRouting.total_tokens).toLocaleString()}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Error state */}
      {error && (
        <div className="rounded-md border border-destructive/50 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Content */}
      {displayContent ? (
        <Card>
          <CardContent className="p-6">
            <div className="prose prose-sm max-w-none dark:prose-invert">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{displayContent}</ReactMarkdown>
            </div>
            {isLive && (
              <span className="inline-block h-4 w-0.5 bg-foreground animate-pulse ml-0.5 align-text-bottom" />
            )}
          </CardContent>
        </Card>
      ) : (
        summary.status === 'pending' && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground py-8 justify-center">
            <Loader2 className="h-4 w-4 animate-spin" />
            Waiting for summarization to begin…
          </div>
        )
      )}
    </div>
  )
}
