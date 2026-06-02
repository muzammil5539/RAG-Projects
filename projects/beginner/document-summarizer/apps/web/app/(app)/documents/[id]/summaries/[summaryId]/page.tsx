'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { ArrowLeft, Bookmark, BookmarkCheck, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { SummaryStream } from '@/components/SummaryStream'
import { useSummary } from '@/hooks/useSummaries'
import { useSavedSummariesStore } from '@/store/savedSummaries'

export default function SummaryPage({
  params,
}: {
  params: { id: string; summaryId: string }
}) {
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])

  const { data: summary, isLoading } = useSummary(params.id, params.summaryId)
  const saveSummary = useSavedSummariesStore((s) => s.save)
  const unsaveSummary = useSavedSummariesStore((s) => s.unsave)
  const isSaved = useSavedSummariesStore((s) => s.isSaved(params.summaryId))

  if (isLoading || !summary) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
      </div>
    )
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" asChild>
            <Link href={`/documents/${params.id}`}>
              <ArrowLeft className="h-4 w-4" />
            </Link>
          </Button>
          <h1 className="text-2xl font-bold tracking-tight">Summary</h1>
        </div>

        <Button
          type="button"
          variant={mounted && isSaved ? 'default' : 'outline'}
          onClick={() => {
            if (isSaved) {
              unsaveSummary(summary.id)
            } else {
              saveSummary(summary)
            }
          }}
          className="shrink-0"
        >
          {mounted && isSaved ? (
            <>
              <BookmarkCheck className="h-4 w-4 mr-2" />
              Saved for later
            </>
          ) : (
            <>
              <Bookmark className="h-4 w-4 mr-2" />
              Save for later
            </>
          )}
        </Button>
      </div>

      <SummaryStream summary={summary} autoStart />
    </div>
  )
}
