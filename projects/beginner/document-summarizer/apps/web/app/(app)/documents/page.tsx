'use client'

import { useRef, useState } from 'react'
import { Upload, Link2, Loader2, Plus, FileText } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { DocumentCard } from '@/components/DocumentCard'
import { useDocuments, useUploadDocument, useIngestUrl } from '@/hooks/useDocuments'

export default function DocumentsPage() {
  const { data, isLoading, isError } = useDocuments()
  const { mutateAsync: upload, isPending: uploading } = useUploadDocument()
  const { mutateAsync: ingestUrl, isPending: ingesting } = useIngestUrl()

  const [tab, setTab] = useState<'file' | 'url'>('file')
  const [url, setUrl] = useState('')
  const [urlTitle, setUrlTitle] = useState('')
  const [uploadError, setUploadError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const [dragging, setDragging] = useState(false)

  async function handleFile(file: File) {
    setUploadError(null)
    try {
      await upload(file)
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed')
    }
  }

  async function handleUrlSubmit(e: React.FormEvent) {
    e.preventDefault()
    setUploadError(null)
    try {
      await ingestUrl({ url, title: urlTitle || undefined })
      setUrl('')
      setUrlTitle('')
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'URL ingestion failed')
    }
  }

  return (
    <div className="space-y-8 max-w-4xl mx-auto">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Documents</h1>
        <p className="text-muted-foreground mt-1">Upload documents or ingest URLs to summarize.</p>
      </div>

      {/* Upload card */}
      <Card>
        <CardHeader className="pb-4">
          <CardTitle className="text-lg flex items-center gap-2">
            <Plus className="h-5 w-5" />
            Add document
          </CardTitle>
          <CardDescription>
            Supported: PDF, DOCX, TXT, MD, HTML · Max 50 MB
          </CardDescription>
        </CardHeader>
        <CardContent>
          {/* Tabs */}
          <div className="flex gap-2 mb-4">
            {(['file', 'url'] as const).map((t) => (
              <button
                key={t}
                onClick={() => { setTab(t); setUploadError(null) }}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                  tab === t
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-muted'
                }`}
              >
                {t === 'file' ? (
                  <span className="flex items-center gap-1.5"><Upload className="h-3.5 w-3.5" />File upload</span>
                ) : (
                  <span className="flex items-center gap-1.5"><Link2 className="h-3.5 w-3.5" />From URL</span>
                )}
              </button>
            ))}
          </div>

          {uploadError && (
            <div className="mb-4 rounded-md bg-destructive/10 border border-destructive/30 px-3 py-2 text-sm text-destructive">
              {uploadError}
            </div>
          )}

          {tab === 'file' ? (
            <div
              className={`relative flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
                dragging
                  ? 'border-primary bg-primary/5'
                  : 'border-muted-foreground/25 hover:border-muted-foreground/50'
              }`}
              onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragging(false)
                const file = e.dataTransfer.files[0]
                if (file) handleFile(file)
              }}
              onClick={() => fileRef.current?.click()}
            >
              {uploading ? (
                <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
              ) : (
                <Upload className="h-8 w-8 text-muted-foreground" />
              )}
              <p className="mt-2 text-sm font-medium">
                {uploading ? 'Uploading…' : 'Drag & drop or click to upload'}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">PDF, DOCX, TXT, MD, HTML</p>
              <input
                ref={fileRef}
                type="file"
                className="hidden"
                accept=".pdf,.docx,.doc,.txt,.md,.html"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  if (file) handleFile(file)
                  e.target.value = ''
                }}
              />
            </div>
          ) : (
            <form onSubmit={handleUrlSubmit} className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="url">URL</Label>
                <Input
                  id="url"
                  type="url"
                  placeholder="https://example.com/document.pdf"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="title">Title (optional)</Label>
                <Input
                  id="title"
                  placeholder="My document title"
                  value={urlTitle}
                  onChange={(e) => setUrlTitle(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={ingesting}>
                {ingesting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Ingest URL
              </Button>
            </form>
          )}
        </CardContent>
      </Card>

      {/* Document list */}
      {isLoading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      ) : isError ? (
        <div className="text-center py-12 text-muted-foreground text-sm">
          Failed to load documents. Check your connection and API settings.
        </div>
      ) : !data?.items.length ? (
        <div className="flex flex-col items-center justify-center py-16 text-center gap-3">
          <FileText className="h-12 w-12 text-muted-foreground/40" />
          <p className="text-muted-foreground">No documents yet. Upload one above to get started.</p>
        </div>
      ) : (
        <div>
          <h2 className="text-sm font-medium text-muted-foreground mb-3">
            {data.items.length} document{data.items.length !== 1 ? 's' : ''}
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {data.items.map((doc) => (
              <DocumentCard key={doc.id} doc={doc} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
