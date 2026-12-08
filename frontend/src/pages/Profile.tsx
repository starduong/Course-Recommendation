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
import { CareerGoalPicker, FieldOfStudyPicker, type CareerValue, type FieldValue } from '@/components/TaxonomyPicker'
import type { InteractionStatus, Knowledge, Profile as ProfileT, ProfileInput } from '@/types'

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
  // Ngành / mục tiêu đã chọn trong danh mục; *Touched = người học đã chọn lại trong phiên này
  const [fieldSel, setFieldSel] = useState<FieldValue | null>(null)
  const [careerSel, setCareerSel] = useState<CareerValue | null>(null)
  const [fieldTouched, setFieldTouched] = useState(false)
  const [careerTouched, setCareerTouched] = useState(false)

  useEffect(() => {
    if (prof.data) {
      const { field_of_study, interests, career_goal, learning_history_note } = prof.data
      setF({ field_of_study: field_of_study ?? '', interests, career_goal: career_goal ?? '', learning_history_note: learning_history_note ?? '' })
      const [fs, cs] = selectionsOf(prof.data)
      setFieldSel(fs); setCareerSel(cs); setFieldTouched(false); setCareerTouched(false)
    }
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
      if (blocked) { setStep(1); throw new Error(blocked) }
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
      toast.success(p.has_vector ? 'Đã lưu User Profile và cập nhật vector e5-base-v2 của từng chunk' : 'Đã lưu User Profile')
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
        <InfoTip>Mỗi trường hồ sơ là một chunk riêng (ngành, mục tiêu nghề, sở thích), mã hóa riêng bằng e5-base-v2 + BM25 cho mô hình lai. Với mục tiêu nghề, văn bản đưa vào mô hình là mô tả nghề O*NET của nghề đã chọn (không phải tên nghề). Knowledge & Skills được tổng hợp tự động từ các khóa đã học.</InfoTip></span>} />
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
                <TaxonomyField label="Field of Study" info="Ngành học được chuẩn hóa về 1 mã ISCED-F 2013 (UNESCO). Gõ tên ngành theo cách bạn quen gọi, hệ thống gợi ý theo quy ước dự án, trùng tên, chữ và độ gần nghĩa BGE-M3 – bạn chọn 1 mã trong danh sách.">
                  <FieldOfStudyPicker value={fieldSel} popular={o?.popular_fields}
                    legacyText={!fieldSel && prof.data!.taxonomy.field_state === 'legacy_text' ? f.field_of_study : null}
                    onChange={(v) => { setFieldSel(v); setFieldTouched(true); set('field_of_study', v?.field.name ?? '') }} />
                </TaxonomyField>
                <TaxonomyField label="Career Goal" info="Mục tiêu nghề được chuẩn hóa về 1 nghề O*NET-SOC 2019. Có thể gõ chức danh (vd. Software Engineer) – hệ thống tra 1.016 nghề và hơn 60 nghìn chức danh thay thế. Nếu chưa có nghề cụ thể, chỉ chọn nhóm nghề lớn (SOC major).">
                  <CareerGoalPicker value={careerSel} popular={o?.popular_careers}
                    legacyText={!careerSel && prof.data!.taxonomy.career_state === 'legacy_text' ? f.career_goal : null}
                    onChange={(v) => { setCareerSel(v); setCareerTouched(true); set('career_goal', v ? (v.onet?.title ?? v.major.name) : '') }} />
                </TaxonomyField>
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
            <CardHeader title="Semantic Representation" info="Chunk hồ sơ × chunk khóa (e5-base-v2), ghép bằng hệ số hồi quy logistic của mô hình lai. Khóa gần nhất = phần ngữ nghĩa-hồ sơ của điểm gợi ý (z-score)." />
            <div className="space-y-5 p-5 text-sm">
              {rep.isLoading ? <ListSkeleton rows={3} className="!p-0" /> : rep.isError ? <ErrorState error={rep.error} onRetry={() => rep.refetch()} /> : !rep.data?.has_vector ? (
                <EmptyState className="!py-6" title="No profile chunks yet" description="Add Field of Study, Interests or Career Goal." />
              ) : (<>
                <div className="space-y-2">{(rep.data.chunks ?? []).map((c) => (
                  <div key={c.key}><p className="mb-1 text-xs text-slate-400">{c.label}</p><p className="line-clamp-3 rounded-lg bg-slate-50 px-3 py-2 font-mono text-xs leading-relaxed text-slate-600">{c.text}</p></div>
                ))}</div>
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

/** Lựa chọn danh mục hiện có của hồ sơ (từ API profile.taxonomy). */
function selectionsOf(p: ProfileT): [FieldValue | null, CareerValue | null] {
  const t = p.taxonomy
  const fs = t?.field_isced ? { field: t.field_isced, input: t.field_input ?? null, match: t.field_match ?? null } : null
  const cs = t?.career_soc_major ? { onet: t.career_onet ?? null, major: t.career_soc_major, input: t.career_input ?? null, match: t.career_match ?? null } : null
  return [fs, cs]
}

/** Nhãn + thông tin cho ô chọn danh mục (không bọc <label> để click trong danh sách không bị chuyển focus). */
function TaxonomyField({ label, info, children }: { label: string; info: string; children: React.ReactNode }) {
  return (
    <div>
      <span className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-slate-700">{label}<InfoTip>{info}</InfoTip></span>
      {children}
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
          <InfoTip>Lịch sử học được dùng bởi CF (ItemKNN, BPR-MF, NCF), 36 cặp chunk từ vựng / ngữ nghĩa, để tổng hợp Knowledge & Skills và loại khóa đã học khỏi Recommended Courses.</InfoTip></p>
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
