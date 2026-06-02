'use client'

import { useState, useEffect, useMemo } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { ArrowLeft, AlertTriangle, Loader2, BookOpen, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { usePollingDocument } from '@/hooks/useDocuments'
import { useCreateSummary } from '@/hooks/useSummaries'
import { useSavedSummariesStore } from '@/store/savedSummaries'
import { formatBytes, formatDate, formatCost } from '@/lib/utils'

type Strategy = 'auto' | 'stuff' | 'map_reduce' | 'refine' | 'recursive'
type Length = 'short' | 'medium' | 'long'

const STRATEGIES: { value: Strategy; label: string; desc: string }[] = [
  { value: 'auto', label: 'Auto', desc: 'Automatically selects the best strategy' },
  { value: 'stuff', label: 'Stuff', desc: 'Single-pass (small docs ≤ 3k tokens)' },
  { value: 'map_reduce', label: 'Map-Reduce', desc: 'Parallel map + reduce (medium docs)' },
  { value: 'refine', label: 'Refine', desc: 'Iterative refinement (large docs)' },
  { value: 'recursive', label: 'Recursive', desc: 'Two-level map-reduce (very large)' },
]

const LENGTHS: { value: Length; label: string }[] = [
  { value: 'short', label: 'Short' },
  { value: 'medium', label: 'Medium' },
  { value: 'long', label: 'Long' },
]

export default function DocumentPage({ params }: { params: { id: string } }) {
  const router = useRouter()
  const { data: doc, isLoading } = usePollingDocument(params.id, true)
  const { mutateAsync: createSummary, isPending: creating } = useCreateSummary(params.id)
  const savedItems = useSavedSummariesStore((state) => state.items)
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const savedForDocument = useMemo(
    () =>
      savedItems
        .filter((item) => item.documentId === params.id)
        .sort((a, b) => Date.parse(b.savedAt) - Date.parse(a.savedAt)),
    [savedItems, params.id],
  )

  const [strategy, setStrategy] = useState<Strategy>('auto')
  const [length, setLength] = useState<Length>('medium')
  const [focus, setFocus] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  async function handleCreateSummary(e: React.FormEvent) {
    e.preventDefault()
    setFormError(null)
    try {
      const summary = await createSummary({
        strategy,
        length,
        focus: focus || null,
      })
      router.push(`/documents/${params.id}/summaries/${summary.id}`)
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to create summary')
    }
  }

  if (isLoading || !doc) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
      </div>
    )
  }

  const isReady = doc.status === 'ready'

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="icon" asChild>
          <Link href="/documents"><ArrowLeft className="h-4 w-4" /></Link>
        </Button>
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight truncate">{doc.title}</h1>
        </div>
      </div>

      {/* Document metadata */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-muted-foreground" />
            <CardTitle className="text-sm font-medium text-muted-foreground">Document details</CardTitle>
          </div>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-sm">
            <div>
              <p className="text-xs text-muted-foreground">Status</p>
              <Badge
                variant={
                  doc.status === 'ready' ? 'success'
                  : doc.status === 'failed' ? 'destructive'
                  : doc.status === 'processing' ? 'info'
                  : 'warning'
                }
                className="mt-0.5"
              >
                {doc.status}
              </Badge>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Type</p>
              <p className="font-medium">{doc.mime_type.split('/').pop()?.toUpperCase()}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Size</p>
              <p className="font-medium">{formatBytes(doc.byte_size)}</p>
            </div>
            {doc.token_count != null && (
              <div>
                <p className="text-xs text-muted-foreground">Tokens</p>
                <p className="font-medium">{doc.token_count.toLocaleString()}</p>
              </div>
            )}
            {doc.chunk_count != null && (
              <div>
                <p className="text-xs text-muted-foreground">Chunks</p>
                <p className="font-medium">{doc.chunk_count}</p>
              </div>
            )}
            <div>
              <p className="text-xs text-muted-foreground">Uploaded</p>
              <p className="font-medium">{formatDate(doc.created_at)}</p>
            </div>
          </div>

          {doc.pii_detected && (
            <div className="mt-4 flex items-start gap-2 rounded-md bg-yellow-50 border border-yellow-200 px-3 py-2 text-sm text-yellow-800">
              <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
              <div>
                <strong>PII detected</strong> — this document contains potentially sensitive data
                {doc.pii_types?.length ? `: ${doc.pii_types.join(', ')}` : ''}.
              </div>
            </div>
          )}

          {doc.status === 'failed' && (
            <p className="mt-3 text-sm text-destructive">Ingestion failed. Please try re-uploading.</p>
          )}

          {(doc.status === 'pending' || doc.status === 'processing') && (
            <div className="mt-3 flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Document is being processed…
            </div>
          )}
        </CardContent>
      </Card>

      {/* Summary creation form */}
      {isReady && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-primary" />
              Create summary
            </CardTitle>
            <CardDescription>
              Choose a strategy and length, then click Summarize.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateSummary} className="space-y-5">
              {formError && (
                <div className="rounded-md bg-destructive/10 border border-destructive/30 px-3 py-2 text-sm text-destructive">
                  {formError}
                </div>
              )}

              <div className="space-y-2">
                <Label>Strategy</Label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {STRATEGIES.map((s) => (
                    <button
                      key={s.value}
                      type="button"
                      onClick={() => setStrategy(s.value)}
                      className={`text-left rounded-md border px-3 py-2 text-sm transition-colors ${
                        strategy === s.value
                          ? 'border-primary bg-primary/5 text-primary'
                          : 'border-input hover:border-muted-foreground/50'
                      }`}
                    >
                      <div className="font-medium">{s.label}</div>
                      <div className="text-xs text-muted-foreground mt-0.5">{s.desc}</div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <Label>Length</Label>
                <div className="flex gap-2">
                  {LENGTHS.map((l) => (
                    <button
                      key={l.value}
                      type="button"
                      onClick={() => setLength(l.value)}
                      className={`flex-1 rounded-md border py-2 text-sm font-medium transition-colors ${
                        length === l.value
                          ? 'border-primary bg-primary/5 text-primary'
                          : 'border-input hover:border-muted-foreground/50'
                      }`}
                    >
                      {l.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="focus">Focus area <span className="text-muted-foreground font-normal">(optional)</span></Label>
                <Textarea
                  id="focus"
                  placeholder="e.g. focus on technical implementation details…"
                  value={focus}
                  onChange={(e) => setFocus(e.target.value)}
                  maxLength={500}
                  rows={2}
                />
              </div>

              <Button type="submit" disabled={creating} className="w-full">
                {creating ? (
                  <><Loader2 className="h-4 w-4 mr-2 animate-spin" />Creating summary…</>
                ) : (
                  <><Sparkles className="h-4 w-4 mr-2" />Summarize</>
                )}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {mounted && savedForDocument.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Saved summaries</CardTitle>
            <CardDescription>Open a previously saved summary for this document.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {savedForDocument.map((saved) => (
              <Link
                key={saved.summaryId}
                href={`/documents/${saved.documentId}/summaries/${saved.summaryId}`}
                className="block rounded-md border px-3 py-2 hover:border-primary/50 transition-colors"
              >
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge variant="outline">{saved.strategy}</Badge>
                  <Badge variant="secondary">{saved.length}</Badge>
                  <Badge variant={saved.status === 'completed' ? 'success' : 'warning'}>
                    {saved.status}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Saved {formatDate(saved.savedAt)}
                </p>
              </Link>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
