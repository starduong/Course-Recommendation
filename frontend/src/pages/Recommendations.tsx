import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { AlertCircle, ArrowRight, Check, Columns4, RefreshCw, Sparkles, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { GROUP_COLOR, GROUP_LABEL, MODE_LABEL, RecommendationCard } from '@/components/Recommendation'
import { Button, Card, CardHeader, EmptyState, ErrorState, InfoTip, PageHeader, Skeleton, Tabs, TextLink, clsx } from '@/components/ui'
import type { CompareResponse, MethodGroup, Preset, RecMode } from '@/types'

const MODE_INFO: Record<RecMode, string> = {
  hybrid: 'Lai CombSUM: cộng z-score của 5 thành phần (ItemKNN, BPR-MF, NCF, từ vựng, ngữ nghĩa) với trọng số bằng nhau.',
  cf: 'Collaborative Filtering: CombSUM của ItemKNN, BPR-MF và NCF – học từ hành vi của mọi người học.',
  lexical: 'Từ vựng: BM25 trên 6 chunk (tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, nội dung) – 36 cặp chunk khóa đã học × khóa ứng viên + chunk hồ sơ, ghép bằng hồi quy logistic.',
  semantic: 'Ngữ nghĩa: e5-base-v2 trên cùng 6 chunk – 36 cặp chunk + chunk hồ sơ, ghép bằng hồi quy logistic.',
}

export default function Recommendations() {
  const [k, setK] = useState<'5' | '10' | '20'>('10')
  const [mode, setMode] = useState<RecMode | 'compare'>('hybrid')
  const modes = useQuery({ queryKey: ['presets'], queryFn: api.presets, staleTime: 600_000 })
  const q = useQuery({ queryKey: ['recs', k, mode], queryFn: () => api.recommendations(Number(k), mode as RecMode),
    enabled: mode !== 'compare', placeholderData: keepPreviousData })
  const d = mode === 'compare' ? undefined : q.data
  const cur = modes.data?.find((m) => m.key === mode)

  return (
    <div>
      <PageHeader title="Recommended for you" icon={<Sparkles />}
        action={<>
          <Tabs value={k} onChange={setK} items={[{ value: '5', label: 'Top 5' }, { value: '10', label: 'Top 10' }, { value: '20', label: 'Top 20' }]} />
          <Button variant="outline" size="icon" className="h-8 w-8" onClick={() => q.refetch()} disabled={q.isFetching} title="Refresh" aria-label="Refresh">
            <RefreshCw className={clsx('h-4 w-4', q.isFetching && 'animate-spin')} />
          </Button>
        </>} />

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Tabs value={mode} onChange={(v) => setMode(v as RecMode | 'compare')}
          items={[...(['hybrid', 'cf', 'lexical', 'semantic'] as RecMode[]).map((m) => ({ value: m, label: MODE_LABEL[m] })),
            { value: 'compare', label: 'Compare 4' }]} />
        {cur && <ModeMetrics m={cur} />}
      </div>

      {mode === 'compare' ? <CompareView k={Number(k)} /> : <>
        {d && (
          <div className="mb-5 flex flex-wrap items-center gap-2 text-[13px]">
            <Flag ok={d.has_profile} label={`Profile chunks · ${d.profile_chunks.length}`} tip="Ngành, mục tiêu nghề (mô tả nghề O*NET), sở thích – mỗi trường là một chunk, mã hóa riêng." />
            <Flag ok={d.n_history > 0} label={`History · ${d.n_history}`} />
            <Flag ok={d.cf_mode !== 'none'} label={d.cf_mode === 'fold_in' ? 'BPR/NCF · fold-in' : 'BPR/NCF'}
              tip={d.cf_mode === 'trained' ? 'Bạn có trong dữ liệu huấn luyện BPR-MF / NCF.' : d.cf_mode === 'fold_in' ? 'Vector của bạn được ước lượng từ lịch sử học (fold-in), giữ nguyên mô hình đã huấn luyện.' : 'Chưa có lịch sử học → BPR-MF / NCF không có tín hiệu.'} />
            <span className="rounded-full bg-violet-50 px-3 py-1 font-semibold tnum text-violet-700">{d.n_candidates} candidates</span>
            <span className="rounded-full bg-amber-50 px-3 py-1 font-semibold tnum text-amber-700"
              title={`Bị chặn khi duyệt tới Top-${d.rerank.pool}: ${d.rerank.blocked.chain} khóa chưa học khóa trước trong chuỗi, ${d.rerank.blocked.skills} khóa chưa đủ kỹ năng đầu vào (bạn có ${d.rerank.n_known_skills} kỹ năng từ các khóa đã học). ${d.rerank.substituted} khóa được thay bằng bước kế tiếp của chuỗi / khóa bắc cầu.`}>
              {d.n_filtered_prereq} prerequisite-blocked · {d.rerank.substituted} replaced</span>
            {d.rerank.level_order && <span className="rounded-full bg-slate-100 px-3 py-1 font-semibold text-slate-600"
              title={`Trình độ hiện tại: ${d.rerank.user_level ?? "chưa học khóa nào"} (cấp độ cao nhất đã học). Trong ${d.rerank.pool} khóa hợp lệ điểm cao nhất, khóa vượt trình độ xếp sau (cấp càng cao càng sau), còn lại giữ thứ tự điểm. Người mới: Beginner → Mixed → Intermediate → Advanced.`}>Level · {d.rerank.user_level ?? "new learner"}</span>}
            <span className="rounded-full bg-sky-50 px-3 py-1 font-semibold tnum text-sky-700">{d.timings.total_ms.toFixed(0)} ms</span>
            <TextLink to="/insights" className="ml-auto">Pipeline details<ArrowRight className="h-3.5 w-3.5" /></TextLink>
          </div>
        )}

        {d && (d.cold_start || !d.has_profile) && (
          <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200/70 bg-amber-50/60 px-4 py-3 text-[13px] text-amber-900">
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
            <span className="flex-1">
              {d.cold_start ? (d.has_profile ? 'Cold start — chưa có lịch sử học: chỉ các cặp chunk hồ sơ × khóa (từ vựng, ngữ nghĩa) có tín hiệu.' : 'Cold start — chưa có lịch sử và hồ sơ: danh sách sắp theo độ phổ biến.') : 'Chưa có hồ sơ — thêm ngành / mục tiêu nghề để có tín hiệu hồ sơ.'}
            </span>
            <Link to="/profile" className="font-medium text-amber-900 underline-offset-2 hover:underline">Update profile</Link>
          </div>
        )}

        {q.isLoading ? <div className="space-y-3">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>
          : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
            : d!.items.length === 0 ? <EmptyState title="No eligible courses left" description="Các khóa còn lại đều cần khóa trước trong chuỗi hoặc kỹ năng đầu vào bạn chưa có."
              action={<Link to="/courses"><Button variant="outline" size="sm">Browse courses</Button></Link>} />
              : <div className={clsx('space-y-3 transition-opacity', q.isFetching && 'opacity-60')}>{d!.items.map((it) => <RecommendationCard key={it.course.id} item={it} />)}</div>}

        {d && (
          <p className="mt-8 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs tnum text-slate-400">
            <span>{d.experiment.name}</span>
            {d.experiment.test_ndcg10 != null && <span>nDCG@10 val {d.experiment.val_ndcg10} · test {d.experiment.test_ndcg10} · HR@10 {d.experiment.test_hr10}</span>}
            {d.experiment.notebook_coursera && <span>notebook (coursera) test {d.experiment.notebook_coursera.test_ndcg10}</span>}
            <span className="font-mono">{d.experiment.model_version}</span>
            <InfoTip side="top">“Match” là percentile xếp hạng của khóa trong các khóa ứng viên (không phải xác suất).</InfoTip>
          </p>
        )}
      </>}
    </div>
  )
}

function ModeMetrics({ m }: { m: Preset }) {
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
      <span className="font-medium text-slate-700">{m.label}</span>
      {m.test_ndcg10 != null && <span className="tnum">test nDCG@10 <b className="font-mono text-slate-800">{m.test_ndcg10.toFixed(4)}</b></span>}
      {m.test_hr10 != null && <span className="tnum">HR@10 <b className="font-mono text-slate-800">{m.test_hr10.toFixed(4)}</b></span>}
      <InfoTip>{MODE_INFO[m.key]} Số liệu: đánh giá trên dữ liệu của ứng dụng (val chọn cấu hình, test đo một lần){m.notebook_coursera ? `; notebook tập coursera: test nDCG@10 ${m.notebook_coursera.test_ndcg10}` : ''}.</InfoTip>
    </span>
  )
}

/** 4 danh sách cạnh nhau cho cùng người học: lai lấy gì từ từng mô hình. */
function CompareView({ k }: { k: number }) {
  const q = useQuery({ queryKey: ['recs-compare', k], queryFn: () => api.compareModes(Math.min(k, 20)) })
  if (q.isLoading) return <div className="grid gap-4 lg:grid-cols-4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-96" />)}</div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d: CompareResponse = q.data!
  const hyb = new Set(d.lists.hybrid.map((x) => x.course.id))
  return (
    <div className="grid gap-4 lg:grid-cols-4">
      {(['hybrid', 'cf', 'lexical', 'semantic'] as RecMode[]).map((m) => (
        <Card key={m} className="min-w-0">
          <CardHeader title={MODE_LABEL[m]} meta={m === 'hybrid' ? `Top-${d.k}` : `${d.overlap_with_hybrid[m as 'cf']}/${d.k} trùng Hybrid`} info={MODE_INFO[m]} />
          <ol className="divide-y divide-slate-100">
            {d.lists[m].map((x) => (
              <li key={x.course.id} className="flex items-start gap-2 px-4 py-2 text-[13px]">
                <span className="w-5 shrink-0 pt-px text-right font-mono text-xs tnum text-slate-400">{x.rank}</span>
                <div className="min-w-0 flex-1">
                  <Link to={`/courses/${x.course.id}`} className={clsx('line-clamp-2 hover:text-brand-700', m !== 'hybrid' && hyb.has(x.course.id) ? 'font-medium text-slate-800' : 'text-slate-600')}>{x.course.title}</Link>
                  {m === 'hybrid' && (
                    <div className="mt-1 flex h-1.5 overflow-hidden rounded-full bg-slate-100" title={Object.entries(x.groups).map(([g, v]) => `${GROUP_LABEL[g as MethodGroup]} ${v?.toFixed(2)}`).join(' · ')}>
                      {(Object.entries(x.groups) as [MethodGroup, number][]).filter(([, v]) => v > 0).map(([g, v]) => {
                        const tot = Object.values(x.groups).reduce((a, b) => a + Math.max(0, b ?? 0), 0) || 1
                        return <div key={g} style={{ width: `${(v / tot) * 100}%`, background: GROUP_COLOR[g] }} />
                      })}
                    </div>
                  )}
                </div>
                {m !== 'hybrid' && hyb.has(x.course.id) && <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" aria-label="Cũng có trong Hybrid" />}
              </li>
            ))}
          </ol>
        </Card>
      ))}
      <p className="flex items-center gap-2 text-xs text-slate-400 lg:col-span-4"><Columns4 className="h-3.5 w-3.5" />Thanh màu dưới mỗi khóa của Hybrid: tỉ lệ đóng góp dương của CF / từ vựng / ngữ nghĩa. Dấu ✓: khóa cũng có trong Top-{d.k} của Hybrid. Phiên bản {d.model_version}.</p>
    </div>
  )
}

function Flag({ ok, label, tip }: { ok: boolean; label: string; tip?: string }) {
  return (
    <span className={clsx('inline-flex items-center gap-1.5 rounded-full px-3 py-1 font-semibold', ok ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-400')} title={tip}>
      {ok ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <X className="h-3.5 w-3.5" />}{label}
    </span>
  )
}
