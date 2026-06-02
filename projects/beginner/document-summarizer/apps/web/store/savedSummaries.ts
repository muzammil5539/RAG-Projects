import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import type { SummaryOut } from '@/lib/api'

export interface SavedSummary {
  summaryId: string
  documentId: string
  strategy: string
  length: string
  status: SummaryOut['status']
  savedAt: string
}

interface SavedSummariesState {
  items: SavedSummary[]
  save: (summary: SummaryOut) => void
  unsave: (summaryId: string) => void
  isSaved: (summaryId: string) => boolean
}

export const useSavedSummariesStore = create<SavedSummariesState>()(
  persist(
    (set, get) => ({
      items: [],
      save: (summary) =>
        set((state) => {
          const existing = state.items.find((i) => i.summaryId === summary.id)
          if (existing) {
            return {
              items: state.items.map((i) =>
                i.summaryId === summary.id
                  ? {
                      ...i,
                      strategy: summary.strategy,
                      length: summary.length,
                      status: summary.status,
                      savedAt: new Date().toISOString(),
                    }
                  : i,
              ),
            }
          }

          return {
            items: [
              {
                summaryId: summary.id,
                documentId: summary.document_id,
                strategy: summary.strategy,
                length: summary.length,
                status: summary.status,
                savedAt: new Date().toISOString(),
              },
              ...state.items,
            ],
          }
        }),
      unsave: (summaryId) =>
        set((state) => ({
          items: state.items.filter((i) => i.summaryId !== summaryId),
        })),
      isSaved: (summaryId) => get().items.some((i) => i.summaryId === summaryId),
    }),
    {
      name: 'saved-summaries',
    },
  ),
)
