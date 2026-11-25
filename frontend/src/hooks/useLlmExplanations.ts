import { useQueries } from '@tanstack/react-query'
import { api } from '@/api/endpoints'
import type { ExplanationsResponse, LlmExplanation, RecResponse } from '@/types'

/** Trạng thái giải thích LLM của một khóa trong danh sách gợi ý. */
export type LlmState =
  | { state: 'loading' }                          // đang sinh → hiện câu mẫu + chỉ báo nhẹ
  | { state: 'ready'; data: LlmExplanation }      // câu LLM đã qua bộ kiểm tra độ trung thực
  | { state: 'fallback'; data?: LlmExplanation }  // tắt / lỗi / không qua kiểm tra → giữ câu mẫu

const MAX_POLLS = 3   // server báo "pending" (lời gọi đang chạy nền) → hỏi lại, KHÔNG phát sinh lời gọi LLM mới
const POLL_MS = 2000

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

async function fetchBatch(runId: number, ranks: string): Promise<ExplanationsResponse> {
  let res = await api.explanations(runId, ranks)
  for (let i = 0; i < MAX_POLLS && res.pending; i++) {
    await sleep(POLL_MS)
    res = await api.explanations(runId, ranks)
  }
  return res
}

/**
 * Tải giải thích LLM SAU khi danh sách gợi ý đã hiển thị – không chặn trang.
 * Top-K chia thành lô (mặc định 5) → mỗi lô một request song song; lô nào xong hiện trước.
 * Kết quả gắn với run_id nên staleTime = ∞; backend còn cache theo dữ kiện nên lần tải sau gần như tức thì.
 * Trả về {} khi tính năng tắt → card hiển thị câu mẫu như cũ.
 */
export function useLlmExplanations(d: RecResponse | undefined): Record<number, LlmState> {
  const cfg = d?.llm_explanations
  const runId = d?.run_id
  const enabled = !!(cfg?.enabled && runId && d.items.length)
  const size = cfg?.batch_size ?? 5
  const ranks = enabled ? d.items.map((it) => it.rank) : []
  const batches: number[][] = []
  for (let i = 0; i < ranks.length; i += size) batches.push(ranks.slice(i, i + size))

  const results = useQueries({
    queries: batches.map((b) => ({
      queryKey: ['llm-expl', runId, b[0], b[b.length - 1]],
      queryFn: () => fetchBatch(runId!, `${b[0]}-${b[b.length - 1]}`),
      staleTime: Infinity,
      gcTime: 10 * 60_000,
      retry: false,
      refetchOnWindowFocus: false,
    })),
  })

  const out: Record<number, LlmState> = {}
  batches.forEach((b, i) => {
    const r = results[i]
    const byRank = new Map((r.data?.items ?? []).map((x) => [x.rank, x]))
    for (const rank of b) {
      const x = byRank.get(rank)
      if (r.isPending) out[rank] = { state: 'loading' }
      else if (x && (x.source === 'llm' || x.source === 'cache') && x.summary) out[rank] = { state: 'ready', data: x }
      else out[rank] = { state: 'fallback', data: x }
    }
  })
  return out
}
