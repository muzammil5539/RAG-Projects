'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { documents, type DocumentOut } from '@/lib/api'

export const DOCUMENTS_KEY = ['documents']

export function useDocuments() {
  return useQuery({
    queryKey: DOCUMENTS_KEY,
    queryFn: () => documents.list(200, 0),
  })
}

export function useDocument(id: string) {
  return useQuery({
    queryKey: ['document', id],
    queryFn: () => documents.get(id),
    enabled: !!id,
  })
}

export function useUploadDocument() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => documents.upload(file),
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  })
}

export function useIngestUrl() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ url, title }: { url: string; title?: string }) =>
      documents.ingestUrl(url, title),
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  })
}

export function useDeleteDocument() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => documents.delete(id),
    onSuccess: (_data, id) => {
      qc.removeQueries({ queryKey: ['document', id] })
      qc.invalidateQueries({ queryKey: DOCUMENTS_KEY })
    },
  })
}

export function usePollingDocument(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['document', id],
    queryFn: () => documents.get(id),
    enabled: enabled && !!id,
    refetchInterval: (query) => {
      const doc = query.state.data as DocumentOut | undefined
      if (!doc) return 2000
      return doc.status === 'pending' || doc.status === 'processing' ? 2000 : false
    },
  })
}
