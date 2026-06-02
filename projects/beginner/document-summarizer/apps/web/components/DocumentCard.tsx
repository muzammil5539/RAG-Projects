'use client'

import { FileText, Trash2, AlertTriangle, Clock, CheckCircle, XCircle, Loader2 } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { useDeleteDocument } from '@/hooks/useDocuments'
import { formatBytes, formatDate, truncate } from '@/lib/utils'
import type { DocumentOut } from '@/lib/api'

const STATUS_CONFIG = {
  pending: { label: 'Pending', variant: 'warning', Icon: Clock },
  processing: { label: 'Processing', variant: 'info', Icon: Loader2 },
  ready: { label: 'Ready', variant: 'success', Icon: CheckCircle },
  failed: { label: 'Failed', variant: 'destructive', Icon: XCircle },
} as const

export function DocumentCard({ doc }: { doc: DocumentOut }) {
  const router = useRouter()
  const { mutate: deleteDoc, isPending: deleting } = useDeleteDocument()
  const cfg = STATUS_CONFIG[doc.status]

  return (
    <Card className="hover:shadow-md transition-shadow cursor-pointer group">
      <CardHeader
        className="pb-2"
        onClick={() => router.push(`/documents/${doc.id}`)}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <FileText className="h-5 w-5 shrink-0 text-muted-foreground" />
            <CardTitle className="text-base truncate">{truncate(doc.title, 60)}</CardTitle>
          </div>
          <Badge variant={cfg.variant as never}>
            <cfg.Icon
              className={`h-3 w-3 mr-1 ${doc.status === 'processing' ? 'animate-spin' : ''}`}
            />
            {cfg.label}
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="pb-2" onClick={() => router.push(`/documents/${doc.id}`)}>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span>{doc.mime_type.split('/').pop()?.toUpperCase()}</span>
          <span>{formatBytes(doc.byte_size)}</span>
          {doc.token_count != null && <span>{doc.token_count.toLocaleString()} tokens</span>}
          {doc.chunk_count != null && <span>{doc.chunk_count} chunks</span>}
          {doc.pii_detected && (
            <span className="flex items-center gap-1 text-yellow-600">
              <AlertTriangle className="h-3 w-3" /> PII detected
            </span>
          )}
        </div>
        <p className="mt-1 text-xs text-muted-foreground">{formatDate(doc.created_at)}</p>
      </CardContent>

      <CardFooter className="pt-0 justify-end">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 opacity-0 group-hover:opacity-100 text-destructive hover:text-destructive hover:bg-destructive/10"
          disabled={deleting}
          onClick={(e) => {
            e.stopPropagation()
            if (confirm('Delete this document?')) deleteDoc(doc.id)
          }}
        >
          {deleting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
        </Button>
      </CardFooter>
    </Card>
  )
}
