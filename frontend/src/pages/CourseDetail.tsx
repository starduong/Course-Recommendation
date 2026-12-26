import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BarChart2, Check, ChevronDown, CircleSlash, Clock, Layers, Star, Trash2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { CourseThumb, PartnerMark } from '@/components/visual'
import { TaxonomyPanel } from '@/components/CourseTaxonomy'
import { api } from '@/api/endpoints'
import { useCourseActions } from '@/hooks/useCourseActions'
import { StatusBadge } from '@/components/CourseCard'
import { Badge, Button, Card, CardHeader, ErrorState, LevelBadge, Menu, Skeleton, clsx, fmt } from '@/components/ui'

export default function CourseDetail() {
  const id = Number(useParams().id)
  const q = useQuery({ queryKey: ['course', id], queryFn: () => api.course(id), enabled: Number.isFinite(id) })
  const { enroll, update, remove } = useCourseActions()
  const [openMod, setOpenMod] = useState<number | null>(0)
  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-4 w-24" /><Skeleton className="h-9 w-2/3" /><Skeleton className="h-4 w-1/2" /><Skeleton className="mt-8 h-72" /></div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const c = q.data!
  const objectives = c.learning_objectives?.split(/;\s*|\.\s+(?=[A-Z])/).map((o) => o.trim()).filter(Boolean) ?? []
  const hasSyllabus = c.modules.length > 0 || !!c.syllabus_summary

  return (
    <div>
      <Link to="/courses" className="mb-4 inline-flex items-center gap-1 text-[13px] font-semibold text-brand-600 transition-colors hover:text-brand-800"><ArrowLeft className="h-3.5 w-3.5" />Courses</Link>

      <header className="relative overflow-hidden rounded-2xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-sky-50 p-6 pb-14 sm:p-8 sm:pb-16">
        <div className="grid items-center gap-8 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0">
          {/* Phân loại 3 cấp ở đầu trang: lĩnh vực › lĩnh vực con · chuyên ngành */}
          <TaxonomyPanel domain={c.domain} subdomain={c.subdomain} specialization={c.specialization}
            seriesPos={c.series && c.series_order && c.series_courses.length ? `Course ${c.series_order} of ${c.series_courses.length} in this series` : null} />
          <p className="mt-5 flex items-center gap-2 text-sm font-semibold text-slate-700"><PartnerMark name={c.partner} className="h-7 w-7" />{c.partner}</p>
          <h1 className="mt-3 text-[30px] font-extrabold leading-tight tracking-tight text-ink sm:text-[36px]">{c.title}</h1>

        <div className="mt-6 flex flex-wrap items-center gap-2">
          {!c.status && <Button size="lg" className="px-7" onClick={() => enroll.mutate({ id: c.id, status: 'completed' })} loading={enroll.isPending}><Check className="h-4 w-4" />Completed</Button>}
          {c.status && <div className="flex h-11 items-center gap-3 rounded-md border border-slate-200 bg-white px-3">
            <StatusBadge status={c.status} />
            <Stars value={c.rating_user} onChange={(r) => update.mutate({ id: c.id, rating: r })} />
          </div>}
          {c.status && <Menu items={[
            // Lịch sử gốc của bộ dữ liệu không xóa được (API trả 409) → chỉ cho đánh dấu Not Learned
            { label: 'Mark as Not Learned', icon: <CircleSlash />, onClick: () => update.mutate({ id: c.id, status: 'not_learned' }) },
            { label: 'Remove from history', icon: <Trash2 />, danger: true, hidden: c.history_source !== 'web', onClick: () => remove.mutate(c.id) },
          ]} />}
        </div>
        <p className="mt-3 text-[13px] tnum text-slate-600" title="Learners who completed this course in the current dataset"><b className="font-bold text-ink">{fmt.num(c.learners_count)}</b> learners</p>
        </div>
        <CourseThumb domain={c.domain} title={c.title} seed={c.id} size="lg" className="hidden aspect-[4/3] rounded-2xl shadow-lift lg:block" />
        </div>
      </header>

      <div className="relative z-10 mx-3 -mt-9 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200 shadow-lift sm:mx-8 sm:grid-cols-4 [&>*]:bg-white">
        <HeroStat icon={<BarChart2 />} tone="text-brand-600 bg-brand-50" value={<LevelBadge level={c.level} />} label="Level" />
        <HeroStat icon={<Star />} tone="text-amber-500 bg-amber-50" value={c.rating != null ? <span className="tnum">{c.rating.toFixed(1)} <span className="text-xs font-normal text-slate-500">({fmt.compact(c.rating_count)})</span></span> : '—'} label="Rating" />
        <HeroStat icon={<Clock />} tone="text-emerald-600 bg-emerald-50" value={<span className="tnum">{fmt.hours(c.duration_hours)}</span>} label="Duration" />
        <HeroStat icon={<Layers />} tone="text-violet-600 bg-violet-50"
          value={<span className="tnum">{c.n_modules ? `${c.n_modules} modules` : c.n_lessons != null ? `${fmt.num(c.n_lessons)} lessons` : '—'}</span>}
          label={c.n_modules && c.n_lessons != null ? `${fmt.num(c.n_lessons)} lessons` : 'Course content'} />
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_320px] [&>*]:min-w-0">
        <div className="space-y-6">
          <Section title="About this course">
            <p className="whitespace-pre-line text-[15px] leading-7 text-slate-600">{c.description || <span className="text-slate-400">No description.</span>}</p>
          </Section>

          {/* 6 phần thông tin của khóa = 6 chunk mô hình dùng: Tên (tiêu đề), Mô tả, Mục tiêu học tập, Kỹ năng đạt được,
              Đề cương, Yêu cầu đầu vào (khung Requirements). Phần nào luôn hiện, kể cả khi dữ liệu trống. */}
          <Section title="What you’ll learn">
            {objectives.length > 1 ? (
              <ul className="grid gap-x-8 gap-y-3 md:grid-cols-2">
                {objectives.map((o, i) => <li key={i} className="flex gap-2.5 text-sm leading-relaxed text-slate-600"><Check className="mt-[3px] h-4 w-4 shrink-0 text-emerald-600" />{o}</li>)}
              </ul>
            ) : objectives.length === 1 ? (
              // nguồn dữ liệu nối các mục tiêu bằng dấu cách (mất dấu phân cách) → hiện nguyên đoạn, không tách sai
              <p className="flex gap-2.5 text-sm leading-relaxed text-slate-600"><Check className="mt-[3px] h-4 w-4 shrink-0 text-emerald-600" />{objectives[0]}</p>
            ) : <p className="text-sm text-slate-400">No learning objectives listed for this course.</p>}
          </Section>

          <Section title="Skills you’ll gain" meta={c.skills.length || undefined}>
            {c.skills.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {c.skills.map((s) => <Link key={s} to={`/courses?skill=${encodeURIComponent(s)}`} className="rounded-full bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100">{s}</Link>)}
              </div>
            ) : <p className="text-sm text-slate-400">No skills listed for this course.</p>}
          </Section>

          {!hasSyllabus && <Section title="Syllabus"><p className="text-sm text-slate-400">No syllabus listed for this course.</p></Section>}

          {c.syllabus_summary && c.modules.length === 0 && (
            <Section title="Syllabus" meta={c.n_lessons != null ? `${fmt.num(c.n_lessons)} lessons` : undefined}>
              <p className="whitespace-pre-line text-[15px] leading-7 text-slate-600">{c.syllabus_summary}</p>
              <p className="mt-3 text-xs text-slate-400">The source lists a course summary and lesson count only, without a module breakdown.</p>
            </Section>
          )}

          {c.modules.length > 0 && (
            <Card className="overflow-hidden">
              <CardHeader title="Syllabus" meta={`${c.modules.length} modules${c.n_lessons != null ? ` · ${fmt.num(c.n_lessons)} lessons` : ''}`} />
              <div className="divide-y divide-slate-100">
                {c.modules.map((m, i) => (
                  <div key={i}>
                    <button onClick={() => setOpenMod(openMod === i ? null : i)} aria-expanded={openMod === i}
                      className="flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-slate-50/80">
                      <span className="flex min-w-0 items-center gap-3.5">
                        <span className={clsx('flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-mono text-xs tnum', openMod === i ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-500')}>{i + 1}</span>
                        <span className="line-clamp-2 text-sm font-semibold text-slate-800">{m.title || `Module ${i + 1}`}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2 text-xs tnum text-slate-400">{m.lessons.length ? `${m.lessons.length} lessons` : 'No lessons'}<ChevronDown className={clsx('h-4 w-4 transition-transform', openMod === i && 'rotate-180')} /></span>
                    </button>
                    {openMod === i && (
                      <div className="animate-fade-in px-5 pb-4 pl-[62px]">
                        {m.description && <p className="mb-2 text-[13px] leading-relaxed text-slate-500">{m.description}</p>}
                        {m.lessons.length > 0 && <ul className="space-y-1.5">{m.lessons.map((l, j) => <li key={j} className="flex gap-2 text-[13px] text-slate-600"><span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-slate-300" />{l}</li>)}</ul>}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>

        <aside className="space-y-6 lg:sticky lg:top-32 lg:self-start">
          <Card>
            <CardHeader title="Requirements" />
            <div className="space-y-4 p-5 text-sm">
              {c.required_skills.length > 0 ? (
                <div><p className="mb-2 text-xs font-medium text-slate-400">Prerequisite skills</p><div className="flex flex-wrap gap-1.5">{c.required_skills.map((s) => <Badge key={s} color="amber">{s}</Badge>)}</div></div>
              ) : c.prerequisite_source === 'beginner_none' || c.prerequisite_source === 'explicit_none'
                ? <p className="flex items-center gap-2 text-[13px] text-slate-600"><Check className="h-4 w-4 text-emerald-600" />No prior knowledge required.</p>
                : <p className="text-[13px] text-slate-500">{c.recommended_background ? 'No specific prerequisite skills listed.' : 'No prerequisite information.'}</p>}
            </div>
          </Card>

          {c.instructors && (
            <Card>
              <CardHeader title="Instructors" />
              <ul className="space-y-3 p-5">
                {c.instructors.split(';').map((n) => n.trim()).filter(Boolean).map((n) => (
                  <li key={n} className="flex items-center gap-3 text-[13px] font-medium text-slate-700">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-500">{fmt.initial(n)}</span>{n}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {c.series_courses.length > 0 && (
            <Card>
              <CardHeader title={c.series ?? 'Series'} meta={c.series_courses.length} />
              <ol className="p-2">{c.series_courses.map((s) => (
                <li key={s.id}><Link to={`/courses/${s.id}`} className={clsx('flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition-colors', s.id === c.id ? 'bg-brand-50 font-semibold text-brand-800' : 'text-slate-600 hover:bg-slate-50')}>
                  <span className={clsx('flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-2xs tnum', s.status === 'completed' ? 'bg-emerald-500 text-white' : 'bg-white text-slate-500 ring-1 ring-slate-200')}>
                    {s.status === 'completed' ? <Check className="h-3 w-3" /> : s.series_order}
                  </span>
                  <span className="line-clamp-2">{s.title}</span></Link></li>
              ))}</ol>
            </Card>
          )}
        </aside>
      </div>
    </div>
  )
}

function Section({ title, meta, children }: { title: string; meta?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} meta={meta} />
      <div className="p-5 sm:p-6">{children}</div>
    </Card>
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
