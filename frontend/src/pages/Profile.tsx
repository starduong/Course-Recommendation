import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Award, Check, ChevronDown, ChevronRight, CircleCheck, ExternalLink, GraduationCap, Save, Search, UserRound,
} from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { Button, Card, ErrorState, PageHeader, Field, InfoTip, Skeleton, clsx, fmt, inputCls } from '@/components/ui'
import { TagInput } from '@/components/TagInput'
import { CareerGoalPicker, FieldOfStudyPicker, type CareerValue, type FieldValue } from '@/components/TaxonomyPicker'
import type { InteractionStatus, Knowledge, KnowledgeSkill, Profile as ProfileT, ProfileInput } from '@/types'

const empty: ProfileInput = { field_of_study: '', interests: [], career_goal: '' }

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
    JSON.stringify([n.trim(), x.field_of_study, x.career_goal, x.interests, fs?.field.code ?? null, cs?.onet.code ?? null])

  useEffect(() => {
    if (prof.data) {
      const { field_of_study, interests, career_goal } = prof.data
      const next = { field_of_study: field_of_study ?? '', interests, career_goal: career_goal ?? '' }
      const [fs, cs] = selectionsOf(prof.data)
      setF(next); setFieldSel(fs); setCareerSel(cs); setFieldTouched(false); setCareerTouched(false)
      setBaseline(snapshot(user?.full_name ?? '', next, fs, cs))
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prof.data])

  const save = useMutation({
    mutationFn: async (finish: boolean) => {
      if (name.trim() && name.trim() !== user?.full_name) setUser(await api.updateMe(name.trim()))
      return api.saveProfile({
        ...f,
        // gửi mã; máy chủ đặt field_of_study / career_goal = tên chuẩn của mã
        field_cip_code: fieldSel?.field.code ?? null,
        field_input: fieldTouched ? fieldSel?.input ?? null : null,
        field_match: fieldTouched ? fieldSel?.match ?? null : null,
        career_onet_code: careerSel?.onet.code ?? null,
        career_soc_major: careerSel?.major.code ?? null,
        career_input: careerTouched ? careerSel?.input ?? null : null,
        career_match: careerTouched ? careerSel?.match ?? null : null,
        onboarding_completed: finish || prof.data?.onboarding_completed,
      })
    },
    onSuccess: (p, finish) => {
      qc.setQueryData(['profile'], p)
      for (const k of ['representation', 'dashboard', 'recs', 'recs-compare']) qc.invalidateQueries({ queryKey: [k] })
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

  // done = đã LƯU trên server (khớp % hoàn thiện); pending = đã chọn trên form nhưng chưa bấm Save
  const checklist = [
    { label: 'Full name', done: !!user?.full_name?.trim(), filled: !!name.trim(), target: 'personal' },
    { label: 'Field of Study', done: !!p.field_of_study, filled: !!f.field_of_study, target: 'career' },
    { label: 'Career Goal', done: !!p.career_goal, filled: !!f.career_goal, target: 'career' },
    { label: 'Interests', done: p.interests.length > 0, filled: f.interests.length > 0, target: 'interests' },
    { label: 'Learning history', done: p.n_history > 0 || p.knowledge.n_learned_courses > 0,
      filled: p.n_history > 0 || p.knowledge.n_learned_courses > 0, target: 'history' },
  ].map((c) => ({ ...c, pending: c.filled !== c.done }))

  return (
    <div className="space-y-6">
      <PageHeader icon={<UserRound />} title={onboarding ? 'Build your User Profile' : 'User Profile'} />
      <div className="grid items-stretch gap-6 lg:grid-cols-[1fr_320px] [&>*]:min-w-0">
        {/* ---------- Form ---------- */}
          <Section id="personal" icon={<UserRound />} title="Profile information">
            <div className="grid gap-x-5 gap-y-4 md:grid-cols-2">
              <Field label="Full Name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Your full name" /></Field>
              <Field label="Email"><input className={inputCls} value={user?.email ?? ''} disabled /></Field>
            </div>
            <div id="career" className="mt-5 grid scroll-mt-32 gap-x-5 gap-y-4 border-t border-slate-100 pt-5 md:grid-cols-2">
              <TaxonomyField label="Field of Study" source={{ label: "CIP 2020 (Classification of Instructional Programs)", href: "https://en.wikipedia.org/wiki/Classification_of_Instructional_Programs" }}>
                <FieldOfStudyPicker value={fieldSel} popular={o?.popular_fields}
                  onChange={(v) => { setFieldSel(v); setFieldTouched(true); set('field_of_study', v?.field.title ?? '') }} />
              </TaxonomyField>
              <TaxonomyField label="Career Goal" source={{ label: "O*NET 2019 (Occupational Information Network)", href: "https://www.onetcenter.org/taxonomy/2019/list.html" }}>
                <CareerGoalPicker value={careerSel} popular={o?.popular_careers}
                  onChange={(v) => { setCareerSel(v); setCareerTouched(true); set('career_goal', v?.onet.title ?? '') }} />
              </TaxonomyField>
            </div>
            <div id="interests" className="mt-5 scroll-mt-32 border-t border-slate-100 pt-5">
              <span className="mb-1.5 block text-[13px] font-medium text-slate-700">Interests</span>
              <TagInput value={f.interests} onChange={(v) => set('interests', v)} suggestions={o?.interests} placeholder="e.g. Machine Learning, Python…" />
            </div>
          </Section>

        {/* ---------- Checklist ---------- */}
          <Card className="flex flex-col">
            <div className="border-b border-slate-100 px-5 py-3.5">
              <div className="mb-2 flex items-baseline justify-between"><h3 className="text-[15px] font-bold text-ink">Profile checklist</h3><span className="text-sm font-semibold tnum text-brand-700">{p.completeness}%</span></div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${p.completeness}%` }} /></div>
            </div>
            <ul className="flex-1 p-2">
              {checklist.map((c) => (
                <li key={c.label}>
                  <button type="button" onClick={() => (c.target === 'history' ? nav('/history') : scrollTo(c.target))} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] transition-colors hover:bg-slate-50">
                    {c.done && !c.pending ? <CircleCheck className="h-[18px] w-[18px] shrink-0 text-emerald-500" />
                      : c.pending ? <span className="h-[18px] w-[18px] shrink-0 rounded-full border-2 border-amber-400 bg-amber-50" />
                        : <span className="h-[18px] w-[18px] shrink-0 rounded-full border-2 border-dashed border-slate-300" />}
                    <span className={clsx('flex-1', c.done && !c.pending ? 'text-slate-700' : 'font-medium text-ink')}>{c.label}</span>
                    {c.pending ? <span className="text-2xs font-semibold text-amber-600">Unsaved</span>
                      : !c.done && <ChevronRight className="h-4 w-4 text-slate-300" />}
                  </button>
                </li>
              ))}
            </ul>
            <p className="border-t border-slate-100 px-5 py-3 text-xs leading-relaxed text-slate-400">
              A complete profile gives better recommendations, especially before you have any learning history.
            </p>
          </Card>
      </div>

      <SkillsCard k={p.knowledge} />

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
  const fs = t?.field_cip ? { field: t.field_cip, input: t.field_input ?? null, match: t.field_match ?? null } : null
  const cs = t?.career_onet && t.career_soc_major ? { onet: t.career_onet, major: t.career_soc_major, input: t.career_input ?? null, match: t.career_match ?? null } : null
  return [fs, cs]
}

/** Nhãn + thông tin cho ô chọn danh mục (không bọc <label> để click trong danh sách không bị chuyển focus). */
function TaxonomyField({ label, source, children }: { label: string; source: { label: string; href: string }; children: ReactNode }) {
  return (
    <div>
      <span className="mb-2 flex flex-col gap-0.5">
        <span className="text-[13px] font-medium text-slate-700">{label}</span>
        <a href={source.href} target="_blank" rel="noopener noreferrer" title="Open the official list"
          className="inline-flex w-fit items-center gap-1 text-xs text-slate-400 transition-colors hover:text-brand-700 hover:underline">
          {source.label}<ExternalLink className="h-3 w-3 shrink-0" />
        </a>
      </span>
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
        <InfoTip align="start">Collected automatically from the skills of the courses you have learned. Core skills are the ones that appear in the most courses.</InfoTip>
        {k.n_learned_courses > 0 && (
          <span className="ml-auto flex items-center gap-4 text-xs text-slate-500">
            <span><b className="font-bold tnum text-ink">{k.n_skills}</b> skills</span>
            <span><b className="font-bold tnum text-ink">{k.n_learned_courses}</b> courses learned</span>
          </span>
        )}
      </div>
      {k.n_learned_courses === 0 ? (
        <div className="flex flex-col items-center px-6 py-10 text-center">
          <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400"><GraduationCap className="h-5 w-5" /></span>
          <p className="text-sm font-semibold text-ink">No skills yet</p>
          <p className="mt-1 text-[13px] text-slate-500">Mark courses as Completed on their course page to build your skill profile.</p>
          <Link to="/courses" className="mt-3 text-[13px] font-semibold text-brand-700 hover:underline">Browse courses</Link>
        </div>
      ) : (
        <div className="space-y-4 p-5">
          <div>
            <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">Core skills</p>
            <ul className="grid gap-x-10 gap-y-3 md:grid-cols-2">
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
