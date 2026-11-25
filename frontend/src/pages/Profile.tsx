import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronLeft, ChevronRight, GraduationCap, Plus, RotateCcw, Search, UserRound } from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { useCourseActions } from '@/hooks/useCourseActions'
import { Button, Card, CardHeader, EmptyState, ErrorState, Field, InfoTip, KV, LevelBadge, ListSkeleton, PageHeader, ProgressBar, Skeleton, StatusDot, clsx, fmt, inputCls } from '@/components/ui'
import { TagInput } from '@/components/TagInput'
import type { InteractionStatus, Knowledge, ProfileInput } from '@/types'

const STEPS = [
  { key: 'basic', title: 'Basic Info' },
  { key: 'goal', title: 'Field & Career' },
  { key: 'interest', title: 'Interests' },
  { key: 'skills', title: 'Knowledge & Skills' },
  { key: 'history', title: 'Completed Courses' },
] as const

const empty: ProfileInput = { field_of_study: '', interests: [], career_goal: '', learning_history_note: '' }

export const STATUS_LABEL: Record<InteractionStatus, string> = { completed: 'Completed', in_progress: 'In Progress', not_learned: 'Not Learned' }
export const STATUS_TONE: Record<InteractionStatus, 'green' | 'brand' | 'slate'> = { completed: 'green', in_progress: 'brand', not_learned: 'slate' }

export default function Profile() {
  const [sp] = useSearchParams()
  const onboarding = sp.get('onboarding') === '1'
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const { user, setUser } = useAuth()
  const prof = useQuery({ queryKey: ['profile'], queryFn: api.profile })
  const opts = useQuery({ queryKey: ['profile-options'], queryFn: api.profileOptions, staleTime: 600_000 })
  const rep = useQuery({ queryKey: ['representation'], queryFn: api.representation })
  const [step, setStep] = useState(0)
  const [f, setF] = useState<ProfileInput>(empty)
  const [name, setName] = useState(user?.full_name ?? '')

  useEffect(() => {
    if (prof.data) {
      const { field_of_study, interests, career_goal, learning_history_note } = prof.data
      setF({ field_of_study: field_of_study ?? '', interests, career_goal: career_goal ?? '', learning_history_note: learning_history_note ?? '' })
    }
  }, [prof.data])

  const save = useMutation({
    mutationFn: async (finish: boolean) => {
      if (name.trim() && name.trim() !== user?.full_name) setUser(await api.updateMe(name.trim()))
      return api.saveProfile({ ...f, onboarding_completed: finish || prof.data?.onboarding_completed })
    },
    onSuccess: (p, finish) => {
      qc.setQueryData(['profile'], p)
      for (const k of ['representation', 'dashboard', 'recs', 'insights']) qc.invalidateQueries({ queryKey: [k] })
      toast.success(p.has_vector ? 'Đã lưu User Profile và cập nhật vector BGE-M3' : 'Đã lưu User Profile')
      if (finish) nav('/recommendations')
    },
    onError: (e) => toast.error(toApiError(e).message),
  })

  if (prof.isLoading) return <div className="space-y-6"><Skeleton className="h-7 w-48" /><Skeleton className="h-[460px]" /></div>
  if (prof.isError) return <ErrorState error={prof.error} onRetry={() => prof.refetch()} />
  const o = opts.data
  const set = <K extends keyof ProfileInput>(k: K, v: ProfileInput[K]) => setF((x) => ({ ...x, [k]: v }))
  const last = step === STEPS.length - 1

  return (
    <div>
      <PageHeader icon={<UserRound />} title={<span className="inline-flex items-center gap-2">{onboarding ? 'Build your User Profile' : 'User Profile'}
        <InfoTip>Field of Study, Interests và Career Goal được mã hóa thành vector BGE-M3 (User Profile embedding). Knowledge & Skills được tổng hợp tự động từ các khóa đã học.</InfoTip></span>} />
      <div className="grid gap-6 xl:grid-cols-[1fr_340px] [&>*]:min-w-0">
        <Card className="flex flex-col">
          <div className="flex gap-6 overflow-x-auto border-b border-slate-100 px-6 scrollbar-none" role="tablist">
            {STEPS.map((s, i) => (
              <button key={s.key} role="tab" aria-selected={i === step} onClick={() => setStep(i)}
                className={clsx('flex h-[52px] shrink-0 items-center gap-2 border-b-2 text-[13px] font-medium transition-colors',
                  i === step ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-800')}>
                <span className={clsx('flex h-5 w-5 items-center justify-center rounded-full text-2xs tnum',
                  i === step ? 'bg-brand-600 text-white' : i < step ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500')}>
                  {i < step ? <Check className="h-3 w-3" /> : i + 1}
                </span>{s.title}
              </button>
            ))}
          </div>
          <div className="min-h-[380px] flex-1 p-6">
            {step === 0 && (
              <div className="grid max-w-2xl gap-5 md:grid-cols-2">
                <Field label="Full Name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} /></Field>
                <Field label="Email"><input className={inputCls} value={user?.email} disabled /></Field>
              </div>
            )}
            {step === 1 && (
              <div className="grid max-w-xl gap-5">
                <Field label="Field of Study" info="Chọn từ gợi ý hoặc tự nhập – BGE-M3 là mô hình đa ngôn ngữ.">
                  <input className={inputCls} list="fos" value={f.field_of_study ?? ''} onChange={(e) => set('field_of_study', e.target.value)} placeholder="e.g. Computer Science" />
                  <datalist id="fos">{o?.fields_of_study.map((x) => <option key={x} value={x} />)}</datalist>
                </Field>
                <Field label="Career Goal" info="Vị trí công việc bạn hướng tới.">
                  <input className={inputCls} list="cg" value={f.career_goal ?? ''} onChange={(e) => set('career_goal', e.target.value)} placeholder="e.g. Data Scientists" />
                  <datalist id="cg">{o?.career_goals.map((x) => <option key={x} value={x} />)}</datalist>
                </Field>
              </div>
            )}
            {step === 2 && (
              <div className="max-w-2xl">
                <Field label="Interests" hint="Press Enter or comma to add.">
                  <TagInput value={f.interests} onChange={(v) => set('interests', v)} suggestions={o?.interests} placeholder="e.g. Machine Learning, Python…" />
                </Field>
              </div>
            )}
            {step === 3 && <KnowledgePanel k={prof.data!.knowledge} />}
            {step === 4 && (
              <div className="space-y-6">
                <CompletedCourses />
                <div className="max-w-2xl">
                  <Field label="Learning outside the system" info="Ghi chú tùy chọn, không dùng để tính điểm gợi ý.">
                    <textarea className={inputCls} rows={2} value={f.learning_history_note ?? ''} onChange={(e) => set('learning_history_note', e.target.value)} placeholder="e.g. Data Structures at university" />
                  </Field>
                </div>
              </div>
            )}
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 px-6 py-4">
            <Button variant="ghost" disabled={step === 0} onClick={() => setStep(step - 1)}><ChevronLeft className="h-4 w-4" />Back</Button>
            <div className="flex gap-2">
              <Button variant="outline" loading={save.isPending && !last} onClick={() => save.mutate(false)}>Save</Button>
              {last ? <Button loading={save.isPending} onClick={() => save.mutate(true)}>Save & see recommendations<ChevronRight className="h-4 w-4" /></Button>
                : <Button onClick={() => { save.mutate(false); setStep(step + 1) }}>Next<ChevronRight className="h-4 w-4" /></Button>}
            </div>
          </div>
        </Card>

        <div className="space-y-6">
          <Card className="p-5">
            <div className="mb-2 flex items-baseline justify-between"><span className="text-[13px] text-slate-500">Profile completeness</span><span className="text-lg font-semibold tnum text-slate-900">{prof.data!.completeness}%</span></div>
            <ProgressBar value={prof.data!.completeness} />
            {prof.data!.missing_fields.length > 0 && <p className="mt-3 text-xs text-slate-400">Missing: {prof.data!.missing_fields.join(', ')}</p>}
          </Card>
          <Card>
            <CardHeader title="Semantic Representation" info="User Profile embedding (BGE-M3)." />
            <div className="space-y-5 p-5 text-sm">
              {rep.isLoading ? <ListSkeleton rows={3} className="!p-0" /> : rep.isError ? <ErrorState error={rep.error} onRetry={() => rep.refetch()} /> : !rep.data?.has_vector ? (
                <EmptyState className="!py-6" title="No vector yet" description="Add Field of Study, Interests or Career Goal." />
              ) : (<>
                <div><p className="mb-1.5 text-xs text-slate-400">Input text</p><p className="rounded-lg bg-slate-50 px-3 py-2.5 font-mono text-xs leading-relaxed text-slate-600">{rep.data.profile_text}</p></div>
                <div className="grid grid-cols-3 gap-3">
                  <KV k="Model" v={rep.data.model.split('/')[1]} mono /><KV k="Dimensions" v={rep.data.dim} mono /><KV k="‖v‖₂" v={rep.data.norm.toFixed(3)} mono />
                </div>
                <VectorStrip values={rep.data.preview} />
                <div>
                  <p className="mb-2 text-xs text-slate-400">Nearest courses</p>
                  <ul className="space-y-1.5">{rep.data.nearest.slice(0, 5).map((n) => (
                    <li key={n.id} className="flex items-center justify-between gap-3 text-[13px]"><Link to={`/courses/${n.id}`} className="truncate text-slate-700 hover:text-brand-700">{n.title}</Link><span className="shrink-0 font-mono text-xs tnum text-slate-400">{n.cosine.toFixed(3)}</span></li>
                  ))}</ul>
                </div>
                <p className="text-2xs tnum text-slate-400">Updated {fmt.datetime(rep.data.updated_at)}</p>
              </>)}
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}

/** Knowledge & Skills – chỉ đọc, tổng hợp từ ky_nang_dat_duoc của các khóa đã học (API: profile.knowledge). */
export function KnowledgePanel({ k, compact }: { k: Knowledge; compact?: boolean }) {
  const [q, setQ] = useState('')
  const [all, setAll] = useState(false)
  const LIMIT = compact ? 18 : 48
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase()
    return t ? k.skills.filter((s) => s.name.toLowerCase().includes(t)) : k.skills
  }, [k.skills, q])
  const visible = all || q ? shown : shown.slice(0, LIMIT)
  if (k.n_learned_courses === 0)
    return <EmptyState icon={<GraduationCap />} title="No Completed Courses yet" description="Skills are collected automatically from the courses you complete." />
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-x-10 gap-y-4">
        <KV k="Skills Acquired" v={<span className="text-xl font-semibold">{k.n_skills}</span>} />
        <KV k="Learned courses" v={<span className="text-xl font-semibold">{k.n_learned_courses}</span>} />
        <KV k="Courses without skills" v={<span className="text-xl font-semibold text-slate-400">{k.n_courses_without_skills}</span>} />
        {!compact && <InfoTip>Nguồn: ky_nang_dat_duoc của các khóa Completed / In Progress; đã gộp trùng và chuẩn hóa. Số bên cạnh là số khóa cung cấp kỹ năng.</InfoTip>}
      </div>
      {k.n_skills > LIMIT && (
        <div className="relative max-w-sm"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className={clsx(inputCls, 'pl-9')} placeholder="Filter skills…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      )}
      <div className="flex flex-wrap gap-1.5">
        {visible.map((s) => (
          <span key={s.name} title={`From: ${s.courses.map((c) => c.title).join(' · ')}`}
            className={clsx('inline-flex h-6 items-center gap-1.5 rounded-md px-2 text-xs font-medium', s.n_courses > 1 ? 'bg-brand-50 text-brand-800' : 'bg-slate-100 text-slate-700')}>
            {s.name}{s.n_courses > 1 && <span className="tnum text-brand-500">{s.n_courses}</span>}
          </span>
        ))}
        {visible.length === 0 && <span className="text-[13px] text-slate-500">No matching skills.</span>}
      </div>
      {!q && shown.length > LIMIT && (
        <button className="text-[13px] font-medium text-slate-500 hover:text-slate-900" onClick={() => setAll(!all)}>{all ? 'Show less' : `Show all ${shown.length}`}</button>
      )}
    </div>
  )
}

export function VectorStrip({ values }: { values: number[] }) {
  const m = Math.max(1e-6, ...values.map(Math.abs))
  return (
    <div>
      <p className="mb-1.5 text-xs text-slate-400">First {values.length} dimensions</p>
      <div className="flex h-10 items-center gap-[2px]" role="img" aria-label={`Vector preview, ${values.length} dimensions`}>
        {values.map((v, i) => (
          <div key={i} title={`d${i}: ${v.toFixed(4)}`} className="flex h-full flex-1 flex-col justify-center">
            <div className={clsx('w-full rounded-[1px]', v >= 0 ? 'bg-brand-500' : 'bg-slate-300')} style={{ height: `${(Math.abs(v) / m) * 50}%`, alignSelf: 'center', transform: `translateY(${v >= 0 ? '-50%' : '50%'})` }} />
          </div>
        ))}
      </div>
    </div>
  )
}

/** Bước 5 – Completed Courses: ghi thẳng vào lịch sử học (bảng interactions). */
function CompletedCourses() {
  const [q, setQ] = useState('')
  const mine = useQuery({ queryKey: ['myCourses'], queryFn: () => api.myCourses() })
  const list = useQuery({ queryKey: ['courses', 'pick', q], queryFn: () => api.courses({ q: q || undefined, page_size: 8 }) })
  const { enroll } = useCourseActions()
  const learnedIds = useMemo(() => new Set(mine.data?.filter((m) => m.status !== 'not_learned').map((m) => m.course.id)), [mine.data])
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="min-w-0">
        <p className="mb-2 flex items-center gap-1.5 text-[13px] font-medium text-slate-700">Add courses
          <InfoTip>Lịch sử học được dùng bởi BM25, BGE, Markov Order-1, để tổng hợp Knowledge & Skills và loại khóa đã học khỏi Recommended Courses.</InfoTip></p>
        <div className="relative mb-3"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><input className={clsx(inputCls, 'pl-9')} placeholder="Search by title or skill…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {list.isLoading && <li><ListSkeleton rows={4} /></li>}
          {list.data?.items.length === 0 && <li className="p-4 text-[13px] text-slate-500">No courses found.</li>}
          {list.data?.items.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <div className="min-w-0"><p className="truncate text-[13px] font-medium text-slate-800">{c.title}</p><div className="mt-0.5 flex items-center gap-3"><LevelBadge level={c.level} /><span className="truncate text-xs text-slate-400">{c.partner}</span></div></div>
              {learnedIds.has(c.id) ? <span className="inline-flex shrink-0 items-center gap-1 px-2 text-xs font-medium text-emerald-600"><Check className="h-3.5 w-3.5" />Added</span>
                : <Button size="sm" variant="outline" loading={enroll.isPending && enroll.variables?.id === c.id} onClick={() => enroll.mutate({ id: c.id, status: 'completed' })}><Plus className="h-3.5 w-3.5" />Add</Button>}
            </li>
          ))}
        </ul>
      </div>
      <div className="min-w-0">
        <p className="mb-2 text-[13px] font-medium text-slate-700">Your history <span className="font-normal tnum text-slate-400">{learnedIds.size}</span></p>
        <ul className="max-h-[372px] divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
          {mine.data?.length === 0 && <li className="p-6 text-center text-[13px] text-slate-400">No courses yet.</li>}
          {mine.data?.map((m) => (
            <li key={m.course.id} className="flex items-center justify-between gap-2 px-3 py-2.5 text-[13px]">
              <Link to={`/courses/${m.course.id}`} className={clsx('truncate hover:text-brand-700', m.status === 'not_learned' ? 'text-slate-400' : 'text-slate-700')}>{m.course.title}</Link>
              <div className="flex shrink-0 items-center gap-1.5">
                <StatusDot tone={STATUS_TONE[m.status]}>{STATUS_LABEL[m.status]}</StatusDot>
                {m.status === 'not_learned' && (
                  <button title="Mark as Completed again" aria-label="Mark as Completed again" onClick={() => enroll.mutate({ id: m.course.id, status: 'completed' })} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><RotateCcw className="h-3.5 w-3.5" /></button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
