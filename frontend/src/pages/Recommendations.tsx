import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { AlertCircle, Check, RefreshCw, Sparkles } from 'lucide-react'
import { api } from '@/api/endpoints'
import { COMP_COLOR, COMP_SHORT, CompDot, GROUP_COLOR, GROUP_LABEL, MODE_LABEL, RecommendationCard } from '@/components/Recommendation'
import { Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, Skeleton, Tabs, clsx } from '@/components/ui'
import type { CompareResponse, ComponentKey, MethodGroup, RankingRow, RecMode } from '@/types'

const MODE_INFO: Record<RecMode, string> = {
  hybrid: 'Công thức λ (BaoCao54, mục 3b): λ·Markov + (1−λ)·[β·BGE-M3 + (1−β)·BM25], λ = λmax·n/(n+μ) – càng nhiều lượt học tiếp từ các khóa bạn đã học thì càng nghiêng về Markov nhưng không vượt λmax, nên nội dung luôn giữ phần còn lại; chưa có thì chỉ dùng nội dung.',
  markov: 'Markov bậc 1: xác suất học tiếp khóa này sau các khóa bạn đã học (đếm lượt chuyển của mọi người học), khóa gần nhất nặng nhất.',
  lexical: 'Từ vựng: BM25 trên 6 chunk (tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, nội dung) – 36 ô khóa đã học × khóa ứng viên + 18 ô hồ sơ, ghép bằng XGBoost LambdaMART.',
  semantic: 'Ngữ nghĩa: BGE-M3 trên cùng 6 chunk – 36 ô + 18 ô hồ sơ, ghép bằng XGBoost LambdaMART.',
}
const MODES: RecMode[] = ['hybrid', 'markov', 'lexical', 'semantic']
/** Chế độ có dữ liệu để chạy: chưa có lịch sử học → ẩn Markov; chưa có cả hồ sơ lẫn lịch sử → ẩn luôn BM25 và BGE-M3
 *  (mọi điểm cá nhân bằng 0, chỉ còn thứ tự theo số lượt học của Hybrid). Chưa biết (đang tải) → hiện đủ. */
function availableModes(info?: { n_history: number; has_profile: boolean }): RecMode[] {
  if (!info) return MODES
  return MODES.filter((m) => m === 'hybrid' || (m === 'markov' ? info.n_history > 0 : info.n_history > 0 || info.has_profile))
}
/** Số khóa gợi ý cố định: luôn Top-10. */
const K = 10

export default function Recommendations() {
  const [mode, setMode] = useState<RecMode | 'compare'>('hybrid')
  const q = useQuery({ queryKey: ['recs', K, mode], queryFn: () => api.recommendations(K, mode as RecMode),
    enabled: mode !== 'compare', placeholderData: keepPreviousData })
  const d = mode === 'compare' ? undefined : q.data
  // n_history / has_profile lấy từ danh sách Hybrid (cùng cache với tab Hybrid) để biết chế độ nào có dữ liệu
  const info = useQuery({ queryKey: ['recs', K, 'hybrid'], queryFn: () => api.recommendations(K, 'hybrid'), placeholderData: keepPreviousData })
  const modes = availableModes(info.data)
  useEffect(() => { if (mode !== 'compare' && !modes.includes(mode)) setMode('hybrid') }, [mode, modes])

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
          items={[...modes.map((m) => ({ value: m, label: MODE_LABEL[m] })),
            { value: 'compare', label: 'Compare' }]} />
      </div>

      {mode === 'compare' ? <CompareView k={K} modes={modes} /> : <>
        {d && !d.has_profile && (
          <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200/70 bg-amber-50/60 px-4 py-3 text-[13px] text-amber-900">
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
            <span className="flex-1">
              No profile yet — add a field of study or career goal to get profile-based recommendations.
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
function CompareView({ k, modes }: { k: number; modes: RecMode[] }) {
  const q = useQuery({ queryKey: ['recs-compare', k], queryFn: () => api.compareModes(Math.min(k, 20)) })
  if (q.isLoading) return <div className="grid gap-4 lg:grid-cols-4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-96" />)}</div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d: CompareResponse = q.data!
  const hyb = new Set(d.lists.hybrid.map((x) => x.course.id))
  return (
    <div className="space-y-6">
    <div className={clsx('grid gap-4', { 1: 'max-w-md', 2: 'md:grid-cols-2', 3: 'md:grid-cols-3', 4: 'md:grid-cols-2 xl:grid-cols-4' }[modes.length])}>
      {modes.map((m) => (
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
    <BlendTable d={d} comps={FORMULA_COMPS.filter((c) => modes.includes(c as RecMode))} />
    </div>
  )
}

const th = 'px-3 py-3 text-2xs font-semibold uppercase tracking-wide text-slate-500'
/** Thứ tự các hạng tử giống câu "Xếp hạng" của panel Why: λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25. */
const FORMULA_COMPS: ComponentKey[] = ['markov', 'semantic', 'lexical']
const W_LABEL: Record<string, string> = { markov: 'λ', semantic: '(1−λ)·β', lexical: '(1−λ)·(1−β)' }
const FILTER_LABEL: Record<string, string> = { chain: 'Chain', skills: 'Skills', hidden: 'Hidden', duplicate: 'Duplicate' }
const shortName = (c: ComponentKey) => COMP_SHORT[c].replace(/ \(.*\)/, '')

/**
 * Bảng "λ formula · z-score blend" – cùng phép tính với danh sách gợi ý và panel Why this course: mọi khóa chưa học theo
 * thứ tự điểm Hybrid, từ vị trí 1 đến khóa cuối của Top-K. Khóa được chọn mang đúng hạng #r của danh sách, điểm hiện
 * cùng số chữ số thập phân; di chuột vào dòng để xem đúng câu "Xếp hạng" của panel Why.
 * Màu luôn theo thành phần (Markov / BGE-M3 / BM25); dấu của z thể hiện bằng hướng thanh quanh vạch 0.
 */
function BlendTable({ d, comps }: { d: CompareResponse; comps: ComponentKey[] }) {
  const pop = d.popularity_only
  const rows = d.ranking
  // Thang chung cho thanh điểm: điểm lớn nhất trong bảng (tài khoản trống: số lượt học lớn nhất).
  const top = Math.max(1e-9, ...rows.map((r) => (pop ? r.learners : r.score)))
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-slate-200/80 bg-gradient-to-b from-slate-50 to-white px-5 py-4">
        <h2 className="text-[15px] font-semibold text-slate-900">λ formula · z-score blend</h2>
        {!pop && d.formula && <WeightSplit d={d} />}
      </div>
      {pop && <p className="border-b border-slate-100 bg-amber-50/60 px-5 py-2.5 text-[13px] text-amber-800">No profile or learning history yet: every course has a personal score of 0, so courses are ordered by number of learners.</p>}
      <div className="max-h-[640px] overflow-auto">
        <table className="w-full min-w-[900px] border-separate border-spacing-0 text-[13px]">
          <thead className="sticky top-0 z-10 bg-white/95 backdrop-blur">
            <tr className="[&>th]:border-b [&>th]:border-slate-200">
              <th className={clsx(th, 'w-[92px] pl-5 text-left')}>Rank</th>
              <th className={clsx(th, 'w-[60px] text-right')} title="Vị trí theo điểm trong mọi khóa chưa học (trước khi loại khóa không đủ điều kiện)">Order</th>
              <th className={clsx(th, 'text-left')}>Course</th>
              {comps.map((c) => (
                <th key={c} className={clsx(th, 'w-[150px] text-right')} title={`z (${COMP_SHORT[c]}) – trọng số ${W_LABEL[c]}`}>
                  <span className="inline-flex items-center gap-1.5 normal-case tracking-normal text-slate-600"><CompDot c={c} />{COMP_SHORT[c]}</span>
                </th>
              ))}
              <th className={clsx(th, 'w-[200px] pr-5 text-right')}>{pop ? 'Learners' : 'Hybrid score'}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const sel = r.status === 'selected'
              const first = sel && r.final_rank === 1
              return (
                <tr key={r.id} title={r.why_score ?? r.filter_reason ?? undefined}
                  className={clsx('[&>td]:border-b [&>td]:border-slate-100 [&>td]:transition-colors',
                    first ? '[&>td]:bg-brand-50/70' : sel ? 'hover:[&>td]:bg-slate-50' : '[&>td]:bg-slate-50/50')}>
                  <td className={clsx('py-2.5 pl-5 pr-3', first && 'shadow-[inset_3px_0_0_#0056d2]')}>
                    {sel ? (
                      <span className={clsx('inline-flex h-6 min-w-[36px] items-center justify-center rounded-md px-1.5 font-mono text-xs font-semibold tnum',
                        first ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700')}>#{r.final_rank}</span>
                    ) : r.status === 'filtered' ? (
                      <span className="inline-flex h-6 items-center rounded-md border border-rose-200 bg-rose-50 px-1.5 text-2xs font-medium text-rose-700">{FILTER_LABEL[r.filter_kind ?? ''] ?? 'Filtered'}</span>
                    ) : <span className="text-slate-300">–</span>}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs tnum text-slate-400">{r.position}</td>
                  <td className="max-w-[320px] px-3 py-2.5">
                    <Link to={`/courses/${r.id}`} className={clsx('block truncate hover:text-brand-700', sel ? 'font-medium text-slate-800' : 'text-slate-400 line-through decoration-slate-300')}>{r.title}</Link>
                  </td>
                  {comps.map((c) => <td key={c} className="px-3 py-2.5 text-right"><ZCell z={r.z[c] ?? 0} w={d.weights[c]} muted={!sel} /></td>)}
                  <td className="py-2.5 pl-3 pr-5"><ScoreCell r={r} pop={pop} top={top} muted={!sel} strong={first} /></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

/** Thanh tỉ trọng của công thức cho người học này: λ (Markov) và (1−λ) chia cho BGE-M3 / BM25. */
function WeightSplit({ d }: { d: CompareResponse }) {
  const parts = FORMULA_COMPS.map((c) => ({ c, w: d.weights[c] ?? 0 })).filter((p) => p.w > 0)
  return (
    <div className="w-full max-w-[440px]">
      <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-slate-100">
        {parts.map((p) => <div key={p.c} className="first:rounded-l-full last:rounded-r-full" title={`${COMP_SHORT[p.c]} × ${p.w.toFixed(4)}`} style={{ width: `${p.w * 100}%`, background: COMP_COLOR[p.c] }} />)}
      </div>
      <div className="mt-1.5 flex justify-between gap-3 text-2xs text-slate-500">
        {parts.map((p) => <span key={p.c} className="inline-flex items-center gap-1"><CompDot c={p.c} />{shortName(p.c)} <b className="font-mono font-semibold tnum text-slate-700">{p.w.toFixed(4)}</b></span>)}
      </div>
    </div>
  )
}

/** z đã chuẩn hóa về (−1; 1), 3 chữ số; di chuột xem đóng góp w×z (thanh màu nằm ở cột Hybrid score). */
function ZCell({ z, w, muted }: { z: number; w?: number; muted?: boolean }) {
  return (
    <span title={w != null ? `${w.toFixed(4)} × ${z.toFixed(3)} = ${(w * z).toFixed(4)}` : undefined}
      className={clsx('font-mono text-xs tnum', muted ? 'text-slate-300' : z < 0 ? 'text-slate-400' : 'text-slate-700')}>{z.toFixed(3)}</span>
  )
}

/** Điểm Hybrid: thanh xếp chồng các phần đóng góp w×z dương (cùng thang cho cả bảng) + số hiển thị như panel Why. */
function ScoreCell({ r, pop, top, muted, strong }: { r: RankingRow; pop: boolean; top: number; muted?: boolean; strong?: boolean }) {
  const parts = pop ? [] : FORMULA_COMPS.map((c) => ({ c, v: Math.max(0, r.contribution[c] ?? 0) })).filter((p) => p.v > 0)
  const posSum = parts.reduce((s, p) => s + p.v, 0)
  const width = Math.max(0, Math.min(1, (pop ? r.learners : r.score) / top)) * 100
  const tip = pop ? undefined : FORMULA_COMPS.map((c) => `${COMP_SHORT[c]}: ${(r.contribution[c] ?? 0).toFixed(4)}`).join('\n')
  return (
    <div className={clsx('flex items-center justify-end gap-3', muted && 'opacity-50')} title={tip}>
      <div className="h-2 w-[104px] shrink-0 overflow-hidden rounded-full bg-slate-100">
        <div className="flex h-full gap-px" style={{ width: `${width}%` }}>
          {pop ? <div className="h-full w-full rounded-full bg-slate-400" />
            : parts.map((p) => <div key={p.c} className="h-full first:rounded-l-full last:rounded-r-full" style={{ width: `${(p.v / (posSum || 1)) * 100}%`, background: COMP_COLOR[p.c] }} />)}
        </div>
      </div>
      <span className={clsx('w-[58px] text-right font-mono tnum', strong ? 'text-[14px] font-semibold text-brand-700' : muted ? 'text-slate-400' : 'font-medium text-slate-900')}>{r.display}</span>
    </div>
  )
}
