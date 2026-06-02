'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { summaries, type CreateSummaryRequest } from '@/lib/api'

export function useSummary(docId: string, summaryId: string) {
  return useQuery({
    queryKey: ['summary', docId, summaryId],
    queryFn: () => summaries.get(docId, summaryId),
    enabled: !!docId && !!summaryId,
  })
}

export function useCreateSummary(docId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: CreateSummaryRequest) => summaries.create(docId, body),
    onSuccess: (data) => {
      qc.setQueryData(['summary', docId, data.id], data)
    },
  })
}
