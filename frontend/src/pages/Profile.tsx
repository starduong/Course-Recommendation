import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Award, BookOpenCheck, Check, ChevronDown, ChevronRight, CircleCheck, GraduationCap, Plus, RotateCcw, Save, Search, UserRound,
} from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { useCourseActions } from '@/hooks/useCourseActions'
import { Button, Card, ErrorState, PageHeader, Field, InfoTip, LevelBadge, ListSkeleton, Skeleton, StatusDot, clsx, fmt, inputCls } from '@/components/ui'
import { TagInput } from '@/components/TagInput'
import { CareerGoalPicker, FieldOfStudyPicker, type CareerValue, type FieldValue } from '@/components/TaxonomyPicker'
import type { InteractionStatus, Knowledge, KnowledgeSkill, Profile as ProfileT, ProfileInput } from '@/types'

const empty: ProfileInput = { field_of_study: '', interests: [], career_goal: '', learning_history_note: '' }

export const STATUS_LABEL: Record<InteractionStatus, string> = { completed: 'Completed', in_progress: 'In Progress', not_learned: 'Not Learned' }
export const STATUS_TONE: Record<InteractionStatus, 'green' | 'brand' | 'slate'> = { completed: 'green', in_progress: 'brand', not_learned: 'slate' }

const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })

export default function Profile() {
  const [sp] = useSearchParams()
  const onboarding = sp.get('onboarding') === '1'
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const { user, setUser } = useAuth()
  const prof = useQuery({ queryKey: ['profile'], queryFn: api.profile })
  const opts = useQuery({ queryKey: ['profile-options'], queryFn: api.profileOptions, staleTime: 600_000 })
  const [f, setF] = useState<ProfileInput>(empty)
  const [name, setName] = useState(user?.full_name ?? '')
  // Ngành / mục tiêu đã chọn trong danh mục; *Touched = người học đã chọn lại trong phiên này
  const [fieldSel, setFieldSel] = useState<FieldValue | null>(null)
  const [careerSel, setCareerSel] = useState<CareerValue | null>(null)
  const [fieldTouched, setFieldTouched] = useState(false)
  const [careerTouched, setCareerTouched] = useState(false)
  const [baseline, setBaseline] = useState('')

  const snapshot = (n: string, x: ProfileInput, fs: FieldValue | null, cs: CareerValue | null) =>
    JSON.stringify([n.trim(), x.field_of_study, x.career_goal, x.interests, x.learning_history_note ?? '', fs?.field.code ?? null, cs?.onet?.code ?? cs?.major.code ?? null])

  useEffect(() => {
    if (prof.data) {
      const { field_of_study, interests, career_goal, learning_history_note } = prof.data
      const next = { field_of_study: field_of_study ?? '', interests, career_goal: career_goal ?? '', learning_history_note: learning_history_note ?? '' }
      const [fs, cs] = selectionsOf(prof.data)
      setF(next); setFieldSel(fs); setCareerSel(cs); setFieldTouched(false); setCareerTouched(false)
      setBaseline(snapshot(user?.full_name ?? '', next, fs, cs))
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prof.data])

  // Ngành / mục tiêu nghề chỉ nhận giá trị thuộc danh mục: chữ cũ chưa có mã phải được chọn lại (hoặc xóa) trước khi lưu
  const legacyBlock = (): string | null => {
    const t = prof.data?.taxonomy
    if (!fieldSel && t?.field_state === 'legacy_text' && f.field_of_study)
      return `Ngành “${f.field_of_study}” không thuộc danh mục ISCED. Hãy chọn lại một ngành trong danh sách hoặc xóa.`
    if (!careerSel && t?.career_state === 'legacy_text' && f.career_goal)
      return `Mục tiêu “${f.career_goal}” không thuộc danh mục O*NET. Hãy chọn lại một nghề trong danh sách hoặc xóa.`
    return null
  }

  const save = useMutation({
    mutationFn: async (finish: boolean) => {
      const blocked = legacyBlock()
      if (blocked) { scrollTo('career'); throw new Error(blocked) }
      if (name.trim() && name.trim() !== user?.full_name) setUser(await api.updateMe(name.trim()))
      return api.saveProfile({
        ...f,
        // có mã → máy chủ tự đặt tên chuẩn; chưa chọn lại → giữ nguyên văn bản đã thuộc danh mục (dataset giữ chữ gốc)
        field_isced_code: fieldSel?.field.code ?? null,
        field_input: fieldTouched ? fieldSel?.input ?? null : null,
        field_match: fieldTouched ? fieldSel?.match ?? null : null,
        career_onet_code: careerSel?.onet?.code ?? null,
        career_soc_major: careerSel?.major.code ?? null,
        career_input: careerTouched ? careerSel?.input ?? null : null,
        career_match: careerTouched ? careerSel?.match ?? null : null,
        onboarding_completed: finish || prof.data?.onboarding_completed,
      })
    },
    onSuccess: (p, finish) => {
      qc.setQueryData(['profile'], p)
      for (const k of ['representation', 'dashboard', 'recs', 'insights']) qc.invalidateQueries({ queryKey: [k] })
      toast.success('Đã lưu User Profile')
      if (finish) nav('/recommendations')
    },
    onError: (e) => toast.error(toApiError(e).message),
  })

  if (prof.isLoading) return (
    <div className="space-y-6"><Skeleton className="h-8 w-48" /><div className="grid gap-6 lg:grid-cols-[1fr_340px]"><Skeleton className="h-[560px]" /><Skeleton className="h-[420px]" /></div></div>
  )
  if (prof.isError) return <ErrorState error={prof.error} onRetry={() => prof.refetch()} />
  const p = prof.data!
  const o = opts.data
  const set = <K extends keyof ProfileInput>(k: K, v: ProfileInput[K]) => setF((x) => ({ ...x, [k]: v }))
  const dirty = baseline !== '' && snapshot(name, f, fieldSel, careerSel) !== baseline

  const checklist = [
    { label: 'Full name', done: !!name.trim(), target: 'personal' },
    { label: 'Field of Study', done: !!f.field_of_study, target: 'career' },
    { label: 'Career Goal', done: !!f.career_goal, target: 'career' },
    { label: 'Interests', done: f.interests.length > 0, target: 'interests' },
    { label: 'Learning history', done: p.n_history > 0 || p.knowledge.n_learned_courses > 0, target: 'history' },
  ]

  return (
    <div className="space-y-6">
      <PageHeader icon={<UserRound />} title={onboarding ? 'Build your User Profile' : 'User Profile'} />
      <div className="grid gap-6 lg:grid-cols-[1fr_340px] [&>*]:min-w-0">
        {/* ---------- Form ---------- */}
        <div className="space-y-6">
          <Section id="personal" icon={<UserRound />} title="Profile information">
            <div className="grid gap-x-5 gap-y-4 md:grid-cols-2">
              <Field label="Full Name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Your full name" /></Field>
              <Field label="Email"><input className={inputCls} value={user?.email ?? ''} disabled /></Field>
            </div>
            <div id="career" className="mt-5 grid scroll-mt-32 gap-x-5 gap-y-4 border-t border-slate-100 pt-5 md:grid-cols-2">
              <TaxonomyField label="Field of Study" info="Ngành học được chuẩn hóa về 1 mã ISCED-F 2013 (UNESCO). Gõ tên ngành theo cách bạn quen gọi rồi chọn 1 mục trong danh sách.">
                <FieldOfStudyPicker value={fieldSel} popular={o?.popular_fields}
                  legacyText={!fieldSel && p.taxonomy.field_state === 'legacy_text' ? f.field_of_study : null}
                  onChange={(v) => { setFieldSel(v); setFieldTouched(true); set('field_of_study', v?.field.name ?? '') }} />
              </TaxonomyField>
              <TaxonomyField label="Career Goal" info="Mục tiêu nghề được chuẩn hóa về 1 nghề O*NET-SOC 2019. Có thể gõ chức danh (vd. Software Engineer); nếu chưa có nghề cụ thể, chọn nhóm nghề lớn.">
                <CareerGoalPicker value={careerSel} popular={o?.popular_careers}
                  legacyText={!careerSel && p.taxonomy.career_state === 'legacy_text' ? f.career_goal : null}
                  onChange={(v) => { setCareerSel(v); setCareerTouched(true); set('career_goal', v ? (v.onet?.title ?? v.major.name) : '') }} />
              </TaxonomyField>
            </div>
            <div id="interests" className="mt-5 scroll-mt-32 border-t border-slate-100 pt-5">
              <span className="mb-1.5 block text-[13px] font-medium text-slate-700">Interests</span>
              <TagInput value={f.interests} onChange={(v) => set('interests', v)} suggestions={o?.interests} placeholder="e.g. Machine Learning, Python…" />
            </div>
          </Section>

          <Section id="history" icon={<BookOpenCheck />} title="Learning history">
            <CompletedCourses />
          </Section>
        </div>

        {/* ---------- Sidebar ---------- */}
        <aside className="space-y-6 lg:sticky lg:top-32 lg:self-start">
          <Card>
            <div className="border-b border-slate-100 px-5 py-3.5">
              <div className="mb-2 flex items-baseline justify-between"><h3 className="text-[15px] font-bold text-ink">Profile checklist</h3><span className="text-sm font-semibold tnum text-brand-700">{p.completeness}%</span></div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${p.completeness}%` }} /></div>
            </div>
            <ul className="p-2">
              {checklist.map((c) => (
                <li key={c.label}>
                  <button type="button" onClick={() => scrollTo(c.target)} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] transition-colors hover:bg-slate-50">
                    {c.done ? <CircleCheck className="h-[18px] w-[18px] shrink-0 text-emerald-500" /> : <span className="h-[18px] w-[18px] shrink-0 rounded-full border-2 border-dashed border-slate-300" />}
                    <span className={clsx('flex-1', c.done ? 'text-slate-700' : 'font-medium text-ink')}>{c.label}</span>
                    {!c.done && <ChevronRight className="h-4 w-4 text-slate-300" />}
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <SkillsCard k={p.knowledge} />
        </aside>
      </div>

      {/* ---------- Sticky action bar ---------- */}
      <div className="sticky bottom-0 z-20 -mx-4 -mb-6 border-t border-slate-200 bg-white/95 backdrop-blur sm:-mx-6 lg:-mx-8 lg:-mb-8">
        <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <p className="flex items-center gap-2 text-[13px] text-slate-500">
            <span className={clsx('h-2 w-2 rounded-full', dirty ? 'bg-amber-400' : 'bg-emerald-500')} />
            {dirty ? 'You have unsaved changes' : p.updated_at ? `All changes saved · ${fmt.datetime(p.updated_at)}` : 'All changes saved'}
          </p>
          <div className="flex gap-2">
            {onboarding ? <>
              <Button variant="outline" loading={save.isPending && save.variables === false} onClick={() => save.mutate(false)}><Save className="h-4 w-4" />Save</Button>
              <Button loading={save.isPending && save.variables === true} onClick={() => save.mutate(true)}>Save & see recommendations<ChevronRight className="h-4 w-4" /></Button>
            </> : (
              <Button disabled={!dirty} loading={save.isPending} onClick={() => save.mutate(false)}><Save className="h-4 w-4" />Save changes</Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function Section({ id, icon, title, children }: { id: string; icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Card id={id} className="scroll-mt-32">
      <div className="flex h-[52px] items-center gap-2 border-b border-slate-100 px-5">
        <span className="text-brand-600 [&>svg]:h-[18px] [&>svg]:w-[18px]">{icon}</span>
        <h2 className="text-[15px] font-bold text-ink">{title}</h2>
      </div>
      <div className="p-5">{children}</div>
    </Card>
  )
}

/** Lựa chọn danh mục hiện có của hồ sơ (từ API profile.taxonomy). */
function selectionsOf(p: ProfileT): [FieldValue | null, CareerValue | null] {
  const t = p.taxonomy
  const fs = t?.field_isced ? { field: t.field_isced, input: t.field_input ?? null, match: t.field_match ?? null } : null
  const cs = t?.career_soc_major ? { onet: t.career_onet ?? null, major: t.career_soc_major, input: t.career_input ?? null, match: t.career_match ?? null } : null
  return [fs, cs]
}

/** Nhãn + thông tin cho ô chọn danh mục (không bọc <label> để click trong danh sách không bị chuyển focus). */
function TaxonomyField({ label, info, children }: { label: string; info: string; children: ReactNode }) {
  return (
    <div>
      <span className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-slate-700">{label}<InfoTip>{info}</InfoTip></span>
      {children}
    </div>
  )
}

const CORE_N = 8

/** Knowledge & Skills – chỉ đọc. Kỹ năng chính = kỹ năng xuất hiện ở nhiều khóa đã học nhất. */
function SkillsCard({ k }: { k: Knowledge }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const ranked = useMemo(() => [...k.skills].sort((a, b) => b.n_courses - a.n_courses || Number(b.completed) - Number(a.completed) || a.name.localeCompare(b.name)), [k.skills])
  const core = ranked.slice(0, CORE_N)
  const rest = ranked.slice(CORE_N)
  const max = Math.max(1, ...core.map((s) => s.n_courses))
  const filtered = useMemo(() => {
    const t = q.trim().toLowerCase()
    return t ? rest.filter((s) => s.name.toLowerCase().includes(t)) : rest
  }, [rest, q])

  return (
    <Card>
      <div className="flex h-[52px] items-center gap-2 border-b border-slate-100 px-5">
        <Award className="h-[18px] w-[18px] text-brand-600" />
        <h3 className="text-[15px] font-bold text-ink">Knowledge & Skills</h3>
        <InfoTip align="end">Tổng hợp tự động từ kỹ năng của các khóa bạn đã học. Kỹ năng chính là những kỹ năng xuất hiện ở nhiều khóa nhất.</InfoTip>
      </div>
      {k.n_learned_courses === 0 ? (
        <div className="flex flex-col items-center px-6 py-10 text-center">
          <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400"><GraduationCap className="h-5 w-5" /></span>
          <p className="text-sm font-semibold text-ink">No skills yet</p>
          <p className="mt-1 text-[13px] text-slate-500">Add completed courses to build your skill profile.</p>
          <button type="button" onClick={() => scrollTo('history')} className="mt-3 text-[13px] font-semibold text-brand-700 hover:underline">Add courses</button>
        </div>
      ) : (
        <div className="space-y-5 p-5">
          <div className="grid grid-cols-2 gap-3">
            <MiniStat label="Skills" value={k.n_skills} />
            <MiniStat label="Courses learned" value={k.n_learned_courses} />
          </div>
          <div>
            <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">Core skills</p>
            <ul className="space-y-2.5">
              {core.map((s) => <SkillBar key={s.name} s={s} ratio={s.n_courses / max} />)}
            </ul>
          </div>
          {rest.length > 0 && (
            <div className="border-t border-slate-100 pt-4">
              <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center justify-between text-[13px] font-semibold text-slate-600 hover:text-ink">
                {open ? 'Hide other skills' : `Show ${rest.length} other skills`}
                <ChevronDown className={clsx('h-4 w-4 transition-transform', open && 'rotate-180')} />
              </button>
              {open && (
                <div className="mt-3 space-y-3">
                  {rest.length > 12 && (
                    <div className="relative"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input className={clsx(inputCls, 'pl-9')} placeholder="Filter skills…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
                  )}
                  <div className="flex max-h-56 flex-wrap content-start gap-1.5 overflow-y-auto">
                    {filtered.map((s) => (
                      <span key={s.name} title={`From: ${s.courses.map((c) => c.title).join(' · ')}`} className="inline-flex h-6 items-center rounded-md bg-slate-100 px-2 text-xs font-medium text-slate-700">{s.name}</span>
                    ))}
                    {filtered.length === 0 && <span className="text-[13px] text-slate-500">No matching skills.</span>}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

function SkillBar({ s, ratio }: { s: KnowledgeSkill; ratio: number }) {
  return (
    <li title={`From: ${s.courses.map((c) => c.title).join(' · ')}`}>
      <div className="mb-1 flex items-center gap-1.5 text-[13px] font-medium text-slate-800">
        <span className="truncate">{s.name}</span>
        {s.completed && <Check className="h-3.5 w-3.5 shrink-0 text-emerald-500" aria-label="From a completed course" />}
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-violet-500" style={{ width: `${Math.max(12, ratio * 100)}%` }} />
      </div>
    </li>
  )
}

function MiniStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2.5">
      <p className="text-lg font-bold leading-tight tnum text-ink">{value}</p>
      <p className="text-xs text-slate-500">{label}</p>
    </div>
  )
}

/** Learning history: thêm khóa đã hoàn thành – ghi thẳng vào lịch sử học (bảng interactions). */
function CompletedCourses() {
  const [q, setQ] = useState('')
  const mine = useQuery({ queryKey: ['myCourses'], queryFn: () => api.myCourses() })
  const list = useQuery({ queryKey: ['courses', 'pick', q], queryFn: () => api.courses({ q: q || undefined, page_size: 6 }) })
  const { enroll } = useCourseActions()
  const learnedIds = useMemo(() => new Set(mine.data?.filter((m) => m.status !== 'not_learned').map((m) => m.course.id)), [mine.data])
  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <div className="min-w-0">
        <p className="mb-2 text-[13px] font-medium text-slate-700">Add completed courses</p>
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
        <p className="mb-2 flex items-center justify-between text-[13px] font-medium text-slate-700">Your courses <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold tnum text-slate-600">{learnedIds.size}</span></p>
        <ul className="max-h-[340px] divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
          {mine.data?.length === 0 && <li className="p-6 text-center text-[13px] text-slate-400">No courses yet.</li>}
          {mine.data?.map((m) => (
            <li key={m.course.id} className="flex items-center justify-between gap-2 px-3 py-2.5 text-[13px]">
              <Link to={`/courses/${m.course.id}`} className={clsx('truncate hover:text-brand-700', m.status === 'not_learned' ? 'text-slate-400' : 'text-slate-700')}>{m.course.title}</Link>
              <div className="flex shrink-0 items-center gap-1.5">
                <StatusDot tone={STATUS_TONE[m.status]}>{STATUS_LABEL[m.status]}</StatusDot>
                {m.status === 'not_learned' && (
                  <button type="button" title="Mark as Completed again" aria-label="Mark as Completed again" onClick={() => enroll.mutate({ id: m.course.id, status: 'completed' })} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><RotateCcw className="h-3.5 w-3.5" /></button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
