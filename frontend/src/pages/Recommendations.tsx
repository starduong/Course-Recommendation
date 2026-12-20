import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { AlertCircle, Check, RefreshCw, Sparkles } from 'lucide-react'
import { api } from '@/api/endpoints'
import { COMP_SHORT, CompDot, GROUP_COLOR, GROUP_LABEL, MODE_LABEL, RecommendationCard } from '@/components/Recommendation'
import { Button, Card, CardHeader, EmptyState, ErrorState, InfoTip, PageHeader, Skeleton, Tabs, clsx } from '@/components/ui'
import type { CompareResponse, ComponentKey, MethodGroup, RecMode } from '@/types'

const MODE_INFO: Record<RecMode, string> = {
  hybrid: 'Công thức λ (BaoCao54, mục 3b): λ·Markov + (1−λ)·[β·BGE-M3 + (1−β)·BM25], λ = λmax·n/(n+μ) – càng nhiều lượt học tiếp từ các khóa bạn đã học thì càng nghiêng về Markov nhưng không vượt λmax, nên nội dung luôn giữ phần còn lại; chưa có thì chỉ dùng nội dung.',
  markov: 'Markov bậc 1: xác suất học tiếp khóa này sau các khóa bạn đã học (đếm lượt chuyển của mọi người học), khóa gần nhất nặng nhất.',
  lexical: 'Từ vựng: BM25 trên 6 chunk (tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, nội dung) – 36 ô khóa đã học × khóa ứng viên + 18 ô hồ sơ, ghép bằng XGBoost LambdaMART.',
  semantic: 'Ngữ nghĩa: BGE-M3 trên cùng 6 chunk – 36 ô + 18 ô hồ sơ, ghép bằng XGBoost LambdaMART.',
}
const MODES: RecMode[] = ['hybrid', 'markov', 'lexical', 'semantic']
/** Số khóa gợi ý cố định: luôn Top-10. */
const K = 10

export default function Recommendations() {
  const [mode, setMode] = useState<RecMode | 'compare'>('hybrid')
  const q = useQuery({ queryKey: ['recs', K, mode], queryFn: () => api.recommendations(K, mode as RecMode),
    enabled: mode !== 'compare', placeholderData: keepPreviousData })
  const d = mode === 'compare' ? undefined : q.data

  return (
    <div>
      <PageHeader title="Recommended for you" icon={<Sparkles />}
        action={<>
          <Button variant="outline" size="icon" className="h-8 w-8" onClick={() => q.refetch()} disabled={q.isFetching} title="Refresh" aria-label="Refresh">
            <RefreshCw className={clsx('h-4 w-4', q.isFetching && 'animate-spin')} />
          </Button>
        </>} />

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Tabs value={mode} onChange={(v) => setMode(v as RecMode | 'compare')}
          items={[...MODES.map((m) => ({ value: m, label: MODE_LABEL[m] })),
            { value: 'compare', label: 'Compare' }]} />
      </div>

      {mode === 'compare' ? <CompareView k={K} /> : <>
        {d && (d.cold_start || !d.has_profile) && (
          <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200/70 bg-amber-50/60 px-4 py-3 text-[13px] text-amber-900">
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
            <span className="flex-1">
              {d.cold_start ? 'Cold start' : 'Chưa có hồ sơ — thêm ngành / mục tiêu nghề để có tín hiệu hồ sơ.'}
            </span>
            <Link to="/profile" className="font-medium text-amber-900 underline-offset-2 hover:underline">Update profile</Link>
          </div>
        )}

        {q.isLoading ? <div className="space-y-3">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>
          : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
            : d!.items.length === 0 ? <EmptyState title="No eligible courses left" description="Các khóa còn lại đều cần khóa trước trong chuỗi hoặc kỹ năng đầu vào bạn chưa có."
              action={<Link to="/courses"><Button variant="outline" size="sm">Browse courses</Button></Link>} />
              : <div className={clsx('space-y-3 transition-opacity', q.isFetching && 'opacity-60')}>{d!.items.map((it) => <RecommendationCard key={it.course.id} item={it} />)}</div>}

      </>}
    </div>
  )
}

/** Tab Compare: các chế độ cạnh nhau cho cùng người học + bảng công thức λ (cùng phép tính với danh sách Hybrid). */
function CompareView({ k }: { k: number }) {
  const q = useQuery({ queryKey: ['recs-compare', k], queryFn: () => api.compareModes(Math.min(k, 20)) })
  if (q.isLoading) return <div className="grid gap-4 lg:grid-cols-4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-96" />)}</div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d: CompareResponse = q.data!
  const hyb = new Set(d.lists.hybrid.map((x) => x.course.id))
  return (
    <div className="space-y-6">
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {MODES.map((m) => (
        <Card key={m} className="min-w-0">
          <CardHeader title={MODE_LABEL[m]} meta={m === 'hybrid' ? `Top-${d.k}` : `${d.overlap_with_hybrid[m] ?? 0}/${d.k} Hybrid`} info={MODE_INFO[m]} />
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
    </div>
    <BlendTable d={d} />
    </div>
  )
}

const th = 'px-3 py-2.5 text-xs font-medium text-slate-400'
/** Thứ tự các hạng tử giống câu "Xếp hạng" của panel Why: λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25. */
const FORMULA_COMPS: ComponentKey[] = ['markov', 'semantic', 'lexical']
const W_LABEL: Record<string, string> = { markov: 'λ', semantic: '(1−λ)·β', lexical: '(1−λ)·(1−β)' }

/**
 * Bảng "λ formula · z-score blend" – cùng phép tính với danh sách gợi ý và panel Why this course: mọi khóa chưa học theo
 * thứ tự điểm Hybrid, từ vị trí 1 đến khóa cuối của Top-K. Khóa được chọn mang đúng hạng #r của danh sách, điểm hiện
 * cùng số chữ số thập phân; di chuột vào dòng để xem đúng câu "Xếp hạng" của panel Why.
 */
function BlendTable({ d }: { d: CompareResponse }) {
  const pop = d.popularity_only
  const rows = d.ranking
  return (
    <Card className="overflow-x-auto">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-slate-100 px-5 py-3.5">
        <h2 className="flex items-center gap-2 text-[15px] font-semibold text-slate-900">λ formula · z-score blend
          <InfoTip>Cùng phép tính với danh sách Hybrid và câu “Xếp hạng” trong Why this course. zᵢ = (sᵢ − mean) / std tính theo từng người trên các khóa chưa học; điểm Hybrid = λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25, λ = λmax·n_u/(n_u+μ). Các khóa xếp theo điểm giảm dần (bằng điểm → nhiều lượt học hơn đứng trước); khóa không đủ điều kiện bị loại, khóa còn lại giữ nguyên thứ tự và nhận hạng #1, #2, …</InfoTip>
        </h2>
      </div>
      {pop && <p className="border-b border-slate-100 px-5 py-2.5 text-[13px] text-slate-500">Chưa có hồ sơ và lịch sử học: điểm cá nhân của mọi khóa bằng 0, thứ tự theo số lượt học.</p>}
      <table className="w-full min-w-[760px] text-[13px]">
        <thead className="border-b border-slate-100">
          <tr>
            <th className={clsx(th, 'pl-5 text-left')} title="Vị trí theo điểm trong mọi khóa chưa học (trước khi loại khóa không đủ điều kiện)">Score order</th>
            <th className={clsx(th, 'text-left')}>Course</th>
            {FORMULA_COMPS.map((c) => (
              <th key={c} className={clsx(th, 'text-right')} title={`z (${COMP_SHORT[c]}) – trọng số ${W_LABEL[c]}`}>
                <span className="inline-flex items-center gap-1.5"><CompDot c={c} />z {COMP_SHORT[c]}</span>
                {d.weights[c] != null && <span className="block font-mono text-[11px] font-normal tnum text-slate-400">× {d.weights[c]!.toFixed(3)}</span>}
              </th>
            ))}
            <th className={clsx(th, 'pr-5 text-right')}>{pop ? 'Learners' : 'Hybrid'}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => {
            const sel = r.status === 'selected'
            return (
              <tr key={r.id} title={r.why_score ?? r.filter_reason ?? undefined} className={clsx(!sel && 'text-slate-400', sel && 'bg-emerald-50/30')}>
                <td className="py-2 pl-5 pr-3 font-mono text-xs tnum text-slate-400">{r.position}</td>
                <td className="max-w-[280px] truncate px-3 py-2"><Link to={`/courses/${r.id}`} className={clsx('hover:text-brand-700', sel ? 'text-slate-800' : 'text-slate-400 line-through decoration-slate-300')}>{r.title}</Link></td>
                {FORMULA_COMPS.map((c) => <td key={c} className="px-3 py-2 text-right"><ZCell z={r.z[c] ?? 0} w={d.weights[c]} /></td>)}
                <td className={clsx('py-2 pl-3 pr-5 text-right font-mono tnum', sel ? 'font-medium text-slate-900' : 'text-slate-400')}>{r.display}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

/** z hiển thị 2 chữ số như câu "Xếp hạng" của panel Why; di chuột xem đóng góp w×z. */
function ZCell({ z, w }: { z: number; w?: number }) {
  const a = Math.min(1, Math.abs(z) / 3)
  return <span title={w != null ? `${w.toFixed(3)} × ${z.toFixed(2)} = ${(w * z).toFixed(3)}` : undefined}
    className="inline-block min-w-[52px] rounded px-1.5 py-0.5 text-right font-mono text-xs tnum text-slate-700" style={{ background: z >= 0 ? `rgba(35,71,235,${a * 0.22})` : `rgba(225,29,72,${a * 0.16})` }}>{z.toFixed(2)}</span>
}
