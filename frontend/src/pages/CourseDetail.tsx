import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BarChart2, Check, CheckCircle2, ChevronDown, Clock, Layers, PlayCircle, Star, Trash2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { CourseThumb, DomainChip, PartnerMark } from '@/components/visual'
import { api } from '@/api/endpoints'
import { useCourseActions } from '@/hooks/useCourseActions'
import { SaveButton, StatusBadge } from '@/components/CourseCard'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, InfoTip, LevelBadge, Menu, Skeleton, UnderlineTabs, clsx, fmt } from '@/components/ui'

export default function CourseDetail() {
  const id = Number(useParams().id)
  const q = useQuery({ queryKey: ['course', id], queryFn: () => api.course(id), enabled: Number.isFinite(id) })
  const { enroll, update, remove } = useCourseActions()
  const [openMod, setOpenMod] = useState<number | null>(0)
  const [related, setRelated] = useState<'similar' | 'next'>('similar')
  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-4 w-24" /><Skeleton className="h-9 w-2/3" /><Skeleton className="h-4 w-1/2" /><Skeleton className="mt-8 h-72" /></div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const c = q.data!
  const objectives = c.learning_objectives?.split(/;\s*|\.\s+(?=[A-Z])/).filter(Boolean) ?? []

  return (
    <div>
      <Link to="/courses" className="mb-4 inline-flex items-center gap-1 text-[13px] font-semibold text-brand-600 transition-colors hover:text-brand-800"><ArrowLeft className="h-3.5 w-3.5" />Courses</Link>

      <header className="relative overflow-hidden rounded-2xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-sky-50 p-6 pb-14 sm:p-8 sm:pb-16">
        <div className="grid items-center gap-8 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-sm font-semibold text-slate-700"><PartnerMark name={c.partner} className="h-7 w-7" />{c.partner}</p>
          <h1 className="mt-3 text-[30px] font-extrabold leading-tight tracking-tight text-ink sm:text-[36px]">{c.title}</h1>
          {c.specialization && <p className="mt-2 text-sm text-slate-600">Part of <span className="font-semibold text-brand-700">{c.specialization}</span></p>}
          {c.domain && <div className="mt-4 flex flex-wrap gap-2">{c.domain.split('; ').map((d) => <DomainChip key={d} domain={d} />)}</div>}

        <div className="mt-6 flex flex-wrap items-center gap-2">
          {!c.status && <>
            <Button size="lg" className="px-7" onClick={() => enroll.mutate({ id: c.id, status: 'in_progress' })} loading={enroll.isPending}><PlayCircle className="h-4 w-4" />Start learning</Button>
            <Button size="lg" variant="outline" onClick={() => enroll.mutate({ id: c.id, status: 'completed' })} disabled={enroll.isPending}><Check className="h-4 w-4" />Completed</Button>
          </>}
          {c.status && <div className="flex h-11 items-center gap-3 rounded-md border border-slate-200 bg-white px-3">
            <StatusBadge status={c.status} />
            <Stars value={c.rating_user} onChange={(r) => update.mutate({ id: c.id, rating: r })} />
          </div>}
          {c.status === 'in_progress' && <Button size="lg" onClick={() => update.mutate({ id: c.id, status: 'completed' })} loading={update.isPending}><CheckCircle2 className="h-4 w-4" />Mark completed</Button>}
          <SaveButton course={c} className="h-11 w-11 rounded-md border border-slate-200 bg-white" />
          {c.status && <Menu items={[{ label: 'Remove from history', icon: <Trash2 />, danger: true, onClick: () => remove.mutate(c.id) }]} />}
        </div>
        <p className="mt-3 text-[13px] tnum text-slate-600"><b className="font-bold text-ink">{fmt.compact(c.enrollment_count)}</b> already enrolled<span className="text-slate-400" title="Learners in dataset"> · {fmt.num(c.learners_in_data)} in dataset</span></p>
        </div>
        <CourseThumb domain={c.domain} title={c.title} seed={c.id} size="lg" className="hidden aspect-[4/3] rounded-2xl shadow-lift lg:block" />
        </div>
      </header>

      <div className="relative z-10 mx-3 -mt-9 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200 shadow-lift sm:mx-8 sm:grid-cols-4 [&>*]:bg-white">
        <HeroStat icon={<BarChart2 />} tone="text-brand-600 bg-brand-50" value={<LevelBadge level={c.level} />} label="Level" />
        <HeroStat icon={<Star />} tone="text-amber-500 bg-amber-50" value={c.rating != null ? <span className="tnum">{c.rating.toFixed(1)} <span className="text-xs font-normal text-slate-500">({fmt.compact(c.rating_count)})</span></span> : '—'} label="Rating" />
        <HeroStat icon={<Clock />} tone="text-emerald-600 bg-emerald-50" value={<span className="tnum">{fmt.hours(c.duration_hours)}</span>} label="Duration" />
        <HeroStat icon={<Layers />} tone="text-violet-600 bg-violet-50" value={<span className="tnum">{c.n_modules} modules</span>} label={`${c.n_lessons} lessons`} />
      </div>

      <div className="mt-10 grid gap-10 xl:grid-cols-[1fr_340px]">
        <div className="min-w-0 space-y-10">
          <section>
            <h2 className="mb-4 text-xl font-bold text-ink">About</h2>
            <p className="max-w-[70ch] whitespace-pre-line text-sm leading-relaxed text-slate-600">{c.description}</p>
            {c.subdomain && (
              <div className="mt-4 flex flex-wrap gap-1.5">
                {c.subdomain?.split('; ').map((d) => <Badge key={d}>{d}</Badge>)}
              </div>
            )}
          </section>

          {objectives.length > 0 && (
            <section>
              <h2 className="mb-4 text-xl font-bold text-ink">What you’ll learn</h2>
              <ul className={clsx("grid gap-x-6 gap-y-3 rounded-xl border border-slate-200 bg-white p-5", objectives.length > 1 && "sm:grid-cols-2")}>
                {objectives.map((o, i) => <li key={i} className="flex gap-2.5 text-sm leading-relaxed text-slate-600"><Check className="mt-[3px] h-4 w-4 shrink-0 text-emerald-600" />{o}</li>)}
              </ul>
            </section>
          )}

          {c.skills.length > 0 && (
            <section>
              <h2 className="mb-4 text-xl font-bold text-ink">Skills Acquired</h2>
              <div className="flex flex-wrap gap-1.5">
                {c.skills.map((s) => <Link key={s} to={`/courses?skill=${encodeURIComponent(s)}`} className="rounded-full bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100">{s}</Link>)}
              </div>
            </section>
          )}

          <section>
            <h2 className="mb-4 flex items-baseline gap-2 text-xl font-bold text-ink">Syllabus<span className="text-xs font-normal tnum text-slate-400">{c.modules.length} modules</span></h2>
            <Card className="divide-y divide-slate-100 overflow-hidden">
              {c.modules.map((m, i) => (
                <div key={i}>
                  <button onClick={() => setOpenMod(openMod === i ? null : i)} aria-expanded={openMod === i}
                    className="flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-slate-50/80">
                    <span className="flex min-w-0 items-center gap-3.5">
                      <span className="w-5 shrink-0 font-mono text-xs tnum text-slate-400">{String(i + 1).padStart(2, '0')}</span>
                      <span className="truncate text-sm font-medium text-slate-800">{m.title}</span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2 text-xs tnum text-slate-400">{m.lessons.length} lessons<ChevronDown className={clsx('h-4 w-4 transition-transform', openMod === i && 'rotate-180')} /></span>
                  </button>
                  {openMod === i && (
                    <div className="animate-fade-in px-5 pb-4 pl-[58px]">
                      {m.description && <p className="mb-2 text-[13px] leading-relaxed text-slate-500">{m.description}</p>}
                      <ul className="space-y-1.5">{m.lessons.map((l, j) => <li key={j} className="flex gap-2 text-[13px] text-slate-600"><span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-slate-300" />{l}</li>)}</ul>
                    </div>
                  )}
                </div>
              ))}
            </Card>
          </section>
        </div>

        <aside className="space-y-6">
          <Card>
            <CardHeader title="Requirements" />
            <div className="space-y-4 p-5 text-sm">
              {c.predecessor && (
                <div className={clsx('rounded-lg px-3 py-2.5', c.predecessor.status ? 'bg-emerald-50' : 'bg-amber-50')}>
                  <p className={clsx('flex items-center gap-1.5 text-xs font-medium', c.predecessor.status ? 'text-emerald-700' : 'text-amber-700')}>
                    Previous course in series {c.predecessor.status ? <Check className="h-3.5 w-3.5" /> : <InfoTip>Bạn chưa học khóa này – Recommendation System sẽ không gợi ý khóa hiện tại cho tới khi hoàn thành khóa trước.</InfoTip>}
                  </p>
                  <Link to={`/courses/${c.predecessor.id}`} className="mt-0.5 block text-[13px] font-medium text-slate-800 hover:underline">{c.predecessor.title}</Link>
                </div>
              )}
              {c.required_skills.length > 0 ? (
                <div><p className="mb-2 text-xs text-slate-400">Prerequisite skills</p><div className="flex flex-wrap gap-1.5">{c.required_skills.map((s) => <Badge key={s} color="amber">{s}</Badge>)}</div></div>
              ) : <p className="text-[13px] text-slate-500">{c.prerequisite_source === 'beginner_none' || c.prerequisite_source === 'explicit_none' ? 'No prior knowledge required.' : 'No prerequisite information.'}</p>}
              {c.recommended_background && <div><p className="mb-1 text-xs text-slate-400">Recommended background</p><p className="text-[13px] leading-relaxed text-slate-600">{c.recommended_background}</p></div>}
              {c.instructors && <div><p className="mb-1 text-xs text-slate-400">Instructors</p><p className="text-[13px] text-slate-600">{c.instructors.replaceAll(';', ',')}</p></div>}
            </div>
          </Card>

          {c.series_courses.length > 0 && (
            <Card>
              <CardHeader title={c.series ?? 'Series'} meta={c.series_courses.length} />
              <ol className="p-2">{c.series_courses.map((s) => (
                <li key={s.id}><Link to={`/courses/${s.id}`} className={clsx('flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition-colors', s.id === c.id ? 'bg-slate-100 font-medium text-slate-900' : 'text-slate-600 hover:bg-slate-50')}>
                  <span className={clsx('flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-2xs tnum', s.status === 'completed' ? 'bg-emerald-500 text-white' : 'bg-white text-slate-500 ring-1 ring-slate-200')}>
                    {s.status === 'completed' ? <Check className="h-3 w-3" /> : s.series_order}
                  </span>
                  <span className="line-clamp-2">{s.title}</span></Link></li>
              ))}</ol>
            </Card>
          )}

          <Card>
            <div className="flex items-center gap-1.5 border-b border-slate-100 px-5">
              <UnderlineTabs value={related} onChange={setRelated} items={[{ value: 'similar', label: 'Similar' }, { value: 'next', label: 'Next courses' }]} />
              <InfoTip className="ml-auto" align="end">{related === 'similar' ? 'Cosine similarity giữa embedding BGE-M3 của các khóa.' : 'Markov Order-1: xác suất chuyển P(next | khóa này) từ dữ liệu lượt học.'}</InfoTip>
            </div>
            <ul className="p-2">
              {related === 'similar' ? (c.similar.length === 0 ? <li><EmptyState title="No data" /></li> : c.similar.map((s) => (
                <RelatedRow key={s.course.id} id={s.course.id} title={s.course.title} value={s.cosine.toFixed(3)} />
              ))) : (c.next_courses.length === 0 ? <li><EmptyState title="No data" /></li> : c.next_courses.map((n) => (
                <RelatedRow key={n.course.id} id={n.course.id} title={n.course.title} value={`${(n.probability * 100).toFixed(1)}%`} />
              )))}
            </ul>
          </Card>
        </aside>
      </div>
    </div>
  )
}

function RelatedRow({ id, title, value }: { id: number; title: string; value: string }) {
  return (
    <li><Link to={`/courses/${id}`} className="flex items-center justify-between gap-3 rounded-lg px-3 py-2 text-[13px] transition-colors hover:bg-slate-50">
      <span className="line-clamp-1 text-slate-700">{title}</span><span className="shrink-0 font-mono text-xs tnum text-slate-400">{value}</span>
    </Link></li>
  )
}

function Stars({ value, onChange }: { value: number | null; onChange: (v: number) => void }) {
  return <span className="flex" title="Your rating">{[1, 2, 3, 4, 5].map((n) => (
    <button key={n} onClick={() => onChange(n)} aria-label={`Rate ${n}`} className="p-0.5"><Star className={clsx('h-3.5 w-3.5 transition-colors', value && n <= value ? 'fill-amber-400 text-amber-400' : 'text-slate-300 hover:text-amber-300')} /></button>
  ))}</span>
}

function HeroStat({ icon, tone, value, label }: { icon: ReactNode; tone: string; value: ReactNode; label: string }) {
  return (
    <div className="flex min-w-0 items-center gap-3 px-5 py-4">
      <span className={clsx("flex h-10 w-10 shrink-0 items-center justify-center rounded-full [&>svg]:h-5 [&>svg]:w-5", tone)}>{icon}</span>
      <div className="min-w-0"><div className="truncate text-[15px] font-bold text-ink">{value}</div><p className="text-xs text-slate-500">{label}</p></div>
    </div>
  )
}
