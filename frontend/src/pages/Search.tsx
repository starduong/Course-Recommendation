import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, ArrowUp, Search as SearchIcon } from 'lucide-react'
import { api } from '@/api/endpoints'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, InfoTip, LEVEL_LABEL, LevelBadge, MeterBar, PageHeader, Skeleton, Tabs, TextLink, clsx, selectCls } from '@/components/ui'
import { SaveButton, StatusBadge } from '@/components/CourseCard'
import type { CourseCard } from '@/types'
import { CourseThumb } from '@/components/visual'

const EXAMPLES = [
  'Machine Learning để trở thành AI Engineer, đã biết Python',
  'Phân tích dữ liệu kinh doanh bằng Excel và SQL',
  'I want to become a UX designer',
  'Tiếng Anh giao tiếp công sở',
  'Bảo mật mạng cho người mới bắt đầu',
]

const CHIP = ['bg-brand-50 text-brand-700', 'bg-emerald-50 text-emerald-700', 'bg-violet-50 text-violet-700', 'bg-amber-50 text-amber-700', 'bg-rose-50 text-rose-700']

type Mode = 'semantic' | 'keyword' | 'compare'
type Row = { course: CourseCard; score: number; label: string }

export default function SearchPage() {
  const [sp, setSp] = useSearchParams()
  const q = sp.get('q') ?? ''
  const mode = (sp.get('mode') as Mode) ?? 'semantic'
  const level = sp.get('level') ?? ''
  const excl = sp.get('exclude') === '1'
  const [text, setText] = useState(q)
  useEffect(() => setText(q), [q])
  const run = (patch: Record<string, string>) => setSp({ ...Object.fromEntries(sp.entries()), ...patch })

  const res = useQuery({
    queryKey: ['search', q, mode, level, excl],
    queryFn: () => api.search({ query: q, k: 10, mode, level: level || undefined, exclude_learned: excl }),
    enabled: q.trim().length >= 2,
  })

  return (
    <div>
      <PageHeader icon={<SearchIcon />} title={<span className="inline-flex items-center gap-2">Semantic Search
        <InfoTip>Truy vấn được mã hóa bằng BGE-M3 và so khớp cosine với embedding từng khóa học. Kết quả chỉ phụ thuộc vào truy vấn, không dùng User Profile.</InfoTip></span>} />

      <form onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 2) run({ q: text.trim() }) }}
        className="rounded-xl border border-slate-200 bg-white shadow-card transition-shadow focus-within:border-brand-500 focus-within:ring-[3px] focus-within:ring-brand-500/15">
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={1000} aria-label="Search query"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }}
          placeholder="Describe what you want to learn, in Vietnamese or English…"
          className="block w-full resize-none rounded-t-xl border-0 bg-transparent px-4 pt-4 text-[15px] text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-0" />
        <div className="flex flex-wrap items-center gap-2 px-3 pb-3 pt-1">
          <Tabs value={mode} onChange={(v) => run({ mode: v })} items={[
            { value: 'semantic', label: 'Semantic · BGE' },
            { value: 'keyword', label: 'Keyword · BM25' },
            { value: 'compare', label: 'Compare' },
          ]} />
          <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={level} onChange={(e) => run({ level: e.target.value })} aria-label="Level">
            <option value="">All levels</option>{Object.entries(LEVEL_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <label className="flex cursor-pointer items-center gap-2 px-1 text-[13px] text-slate-600">
            <input type="checkbox" checked={excl} onChange={(e) => run({ exclude: e.target.checked ? '1' : '' })} className="h-3.5 w-3.5 rounded border-slate-300 accent-brand-600" />Hide completed
          </label>
          <Button type="submit" size="icon" className="ml-auto h-8 w-8 rounded-lg" disabled={text.trim().length < 2} aria-label="Search"><ArrowUp className="h-4 w-4" /></Button>
        </div>
      </form>

      {!q && (
        <div className="mt-5 flex flex-wrap gap-2">
          {EXAMPLES.map((e) => (
            <button key={e} onClick={() => run({ q: e })}
              className={clsx('rounded-full px-3.5 py-2 text-left text-[13px] font-semibold transition-all hover:-translate-y-px hover:shadow-pop', CHIP[EXAMPLES.indexOf(e) % CHIP.length])}>{e}</button>
          ))}
        </div>
      )}

      <div className="mt-8">
        {!q ? null : res.isLoading ? <div className="space-y-2">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-[88px] rounded-xl" />)}</div>
          : res.isError ? <ErrorState error={res.error} onRetry={() => res.refetch()} /> : (() => {
            const d = res.data!
            const sem: Row[] = d.semantic?.results.map((r) => ({ course: r.course, score: r.similarity, label: 'cosine' })) ?? []
            const kw: Row[] = d.keyword?.results.map((r) => ({ course: r.course, score: r.bm25, label: 'BM25' })) ?? []
            return (
              <div>
                <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs tnum text-slate-400">
                  <span>{d.n_candidates} candidates</span>
                  <span>{d.latency_ms.toFixed(0)} ms</span>
                  {d.semantic && <span title={`Encode ${d.semantic.encode_ms.toFixed(0)} ms · retrieval ${d.semantic.retrieval_ms.toFixed(1)} ms`}>{d.semantic.vector_dim}-d vector</span>}
                </div>
                {mode === 'compare' ? (
                  <div className="grid gap-4 lg:grid-cols-2">
                    <Column title="Semantic · BGE" rows={sem} other={new Set(kw.map((r) => r.course.id))} />
                    <Column title="Keyword · BM25" rows={kw} other={new Set(sem.map((r) => r.course.id))} />
                  </div>
                ) : (() => {
                  const rows = mode === 'semantic' ? sem : kw
                  if (!rows.length) return <EmptyState title="No courses found"
                    description={mode === 'keyword' ? 'No course contains these keywords.' : 'Try removing the level filter or “Hide completed”.'}
                    action={mode === 'keyword' ? <Button variant="outline" size="sm" onClick={() => run({ mode: 'semantic' })}>Try Semantic Search</Button> : undefined} />
                  const max = Math.max(...rows.map((r) => r.score))
                  return <Card className="divide-y divide-slate-100 overflow-hidden">{rows.map((r, i) => <ResultRow key={r.course.id} rank={i + 1} {...r} max={max} />)}</Card>
                })()}
                <div className="mt-6 flex justify-center">
                  <TextLink to="/recommendations">See personalized Recommendations<ArrowRight className="h-3.5 w-3.5" /></TextLink>
                </div>
              </div>
            )
          })()}
      </div>
    </div>
  )
}

function ResultRow({ rank, course, score, label, max }: Row & { rank: number; max: number }) {
  return (
    <Link to={`/courses/${course.id}`} className="flex animate-fade-in items-start gap-4 px-5 py-4 transition-colors hover:bg-slate-50/80">
      <CourseThumb domain={course.domain} title={course.title} seed={course.id} size="sm" className="h-14 w-14 shrink-0 rounded-lg"><span className="absolute -left-px -top-px rounded-br-lg bg-white px-1.5 text-2xs font-bold tnum text-ink">{rank}</span></CourseThumb>
      <div className="min-w-0 flex-1">
        <p className="font-bold text-ink">{course.title}</p>
        <p className="mt-0.5 line-clamp-1 text-[13px] text-slate-500">{course.description}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-xs text-slate-500">{course.partner}</span>
          <LevelBadge level={course.level} />
          <StatusBadge status={course.status} />
        </div>
      </div>
      <div className="hidden w-24 shrink-0 pt-0.5 text-right sm:block">
        <p className="font-mono text-sm font-medium tnum text-slate-900">{label === 'cosine' ? score.toFixed(3) : score.toFixed(1)}</p>
        <p className="text-2xs uppercase tracking-wide text-slate-400">{label}</p>
        <MeterBar value={score} max={max} className="mt-1.5" color="bg-brand-500" />
      </div>
      <SaveButton course={course} className="-mr-2" />
    </Link>
  )
}

function Column({ title, rows, other }: { title: string; rows: Row[]; other: Set<number> }) {
  return (
    <Card>
      <CardHeader title={title} meta={rows.length} />
      <ol className="divide-y divide-slate-100">
        {rows.length === 0 && <li><EmptyState title="No results" /></li>}
        {rows.map((r, i) => (
          <li key={r.course.id}><Link to={`/courses/${r.course.id}`} className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-slate-50/80">
            <span className="w-4 font-mono text-xs tnum text-slate-400">{i + 1}</span>
            <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium text-slate-800">{r.course.title}</p><div className="mt-0.5"><LevelBadge level={r.course.level} /></div></div>
            {!other.has(r.course.id) && <Badge color="amber">Unique</Badge>}
            <span className="w-12 text-right font-mono text-xs tnum text-slate-600">{r.label === 'cosine' ? r.score.toFixed(3) : r.score.toFixed(1)}</span>
          </Link></li>
        ))}
      </ol>
    </Card>
  )
}
