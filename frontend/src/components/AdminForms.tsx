import { useMemo, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookPlus, Check, Eye, EyeOff, KeyRound, Shield, User as UserIcon, UserPlus } from 'lucide-react'
import { api, type AdminCourseCreate, type CourseLevel } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useToast } from '@/hooks/useToast'
import { TagInput } from './TagInput'
import { Button, Drawer, Field, FormSection, InfoTip, LEVEL_LABEL, Segmented, clsx, inputCls, selectCls, textareaCls } from './ui'

type Errors = Record<string, string | undefined>
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Mật khẩu ngẫu nhiên đủ chính sách (≥ 8 ký tự, có chữ và số), bỏ ký tự dễ nhầm. */
function randomPassword(n = 12) {
  const L = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ', D = '23456789', A = L + D
  const r = (s: string) => s[crypto.getRandomValues(new Uint32Array(1))[0] % s.length]
  const out = [r(L), r(D), ...Array.from({ length: n - 2 }, () => r(A))]
  return out.sort(() => (crypto.getRandomValues(new Uint8Array(1))[0] & 1 ? 1 : -1)).join('')
}

/* ───────────────────────── Add user ───────────────────────── */

const EMPTY_USER = { full_name: '', email: '', password: '', role: 'user' as 'user' | 'admin' }

export function CreateUserDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [f, setF] = useState(EMPTY_USER)
  const [errs, setErrs] = useState<Errors>({})
  const [show, setShow] = useState(false)
  const qc = useQueryClient()
  const toast = useToast()
  const close = () => { setF(EMPTY_USER); setErrs({}); setShow(false); onClose() }
  const m = useMutation({
    mutationFn: () => api.adminCreateUser({ ...f, full_name: f.full_name.trim(), email: f.email.trim() }),
    onSuccess: (u) => { toast.success(`Đã tạo tài khoản ${u.email}`); qc.invalidateQueries({ queryKey: ['admin', 'users'] }); close() },
    onError: (e) => { const a = toApiError(e); setErrs(a.fieldErrors); if (!Object.keys(a.fieldErrors).length) toast.error(a.message) },
  })
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => { setF({ ...f, [k]: e.target.value }); setErrs({ ...errs, [k]: undefined }) }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const v: Errors = {}
    if (f.full_name.trim().length < 2) v.full_name = 'Họ tên tối thiểu 2 ký tự'
    if (!EMAIL_RE.test(f.email.trim())) v.email = 'Email không hợp lệ'
    if (f.password.length < 8 || !/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) v.password = 'Tối thiểu 8 ký tự, có cả chữ và số'
    setErrs(v)
    if (!Object.keys(v).length) m.mutate()
  }
  return (
    <Drawer open={open} onClose={close} busy={m.isPending} icon={<UserPlus />} width="max-w-md"
      title="Add user" info="Tạo tài khoản web. Người dùng đăng nhập bằng email và mật khẩu này, rồi tự điền hồ sơ."
      footer={<><Button variant="ghost" onClick={close} disabled={m.isPending}>Cancel</Button><Button type="submit" form="create-user" loading={m.isPending}><UserPlus className="h-4 w-4" />Create user</Button></>}>
      <form id="create-user" onSubmit={submit} className="grid gap-5" noValidate>
        <Field label="Full name" required error={errs.full_name}><input className={inputCls} value={f.full_name} onChange={set('full_name')} autoComplete="off" placeholder="Nguyễn Văn A" autoFocus /></Field>
        <Field label="Email" required error={errs.email}><input className={inputCls} type="email" value={f.email} onChange={set('email')} autoComplete="off" placeholder="name@example.com" /></Field>
        <Field label="Password" required error={errs.password} info="Tối thiểu 8 ký tự, có cả chữ và số. Bấm Generate để tạo mật khẩu ngẫu nhiên.">
          <div className="flex gap-2">
            <div className="relative flex-1">
              <input className={clsx(inputCls, 'pr-9 font-mono')} type={show ? 'text' : 'password'} value={f.password} onChange={set('password')} autoComplete="new-password" />
              <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-700">{show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>
            </div>
            <Button type="button" variant="outline" onClick={() => { setF({ ...f, password: randomPassword() }); setShow(true); setErrs({ ...errs, password: undefined }) }}><KeyRound className="h-4 w-4" />Generate</Button>
          </div>
        </Field>
        <Field label="Role" group error={errs.role} info={<>User: người học, dùng trang gợi ý khóa học.<br />Admin: vào được trang Administration để quản lý người dùng, khóa học và nhật ký.</>}>
          <div><Segmented value={f.role} onChange={(role) => setF({ ...f, role })} items={[{ value: 'user', label: 'User', icon: <UserIcon /> }, { value: 'admin', label: 'Admin', icon: <Shield /> }]} /></div>
        </Field>
      </form>
    </Drawer>
  )
}

/* ───────────────────────── Add course ───────────────────────── */

type CourseForm = Omit<AdminCourseCreate, 'duration_hours' | 'n_modules' | 'series_order'> & { duration_hours: string; n_modules: string; series_order: string }
const EMPTY_COURSE: CourseForm = {
  title: '', description: '', learning_objectives: '', content: '', skills: [], required_skills: [], level: 'BEGINNER',
  domains: [], subdomains: [], partner: '', instructors: '', language: 'en', duration_hours: '', n_modules: '', series: '',
  series_order: '', is_active: true,
}
/** 6 chunk của mô hình gợi ý ↔ trường của form (đúng thứ tự course_chunks). */
const CHUNKS: { key: string; label: string; filled: (f: CourseForm) => boolean }[] = [
  { key: 'title', label: 'Title', filled: (f) => !!f.title.trim() },
  { key: 'skills', label: 'Skills gained', filled: (f) => f.skills.length > 0 },
  { key: 'learn', label: 'Objectives', filled: (f) => !!f.learning_objectives?.trim() },
  { key: 'prereq', label: 'Required skills', filled: (f) => f.required_skills.length > 0 },
  { key: 'description', label: 'Description', filled: (f) => !!f.description.trim() },
  { key: 'syllabus', label: 'Syllabus', filled: (f) => !!f.content?.trim() },
]

export function CreateCourseDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [f, setF] = useState<CourseForm>(EMPTY_COURSE)
  const [errs, setErrs] = useState<Errors>({})
  const qc = useQueryClient()
  const toast = useToast()
  const facets = useQuery({ queryKey: ['facets'], queryFn: api.facets, enabled: open, staleTime: 5 * 60_000 })
  const sug = useMemo(() => ({
    skills: facets.data?.skills.map((x) => x.value) ?? [], domains: facets.data?.domains.map((x) => x.value) ?? [],
    subdomains: facets.data?.subdomains.map((x) => x.value) ?? [], series: facets.data?.series.map((x) => x.value) ?? [],
  }), [facets.data])
  const nChunks = CHUNKS.filter((c) => c.filled(f)).length
  const close = () => { setF(EMPTY_COURSE); setErrs({}); onClose() }
  const put = <K extends keyof CourseForm>(k: K, v: CourseForm[K]) => { setF((p) => ({ ...p, [k]: v })); setErrs((e) => ({ ...e, [k]: undefined })) }
  const txt = (k: 'title' | 'description' | 'learning_objectives' | 'content' | 'partner' | 'instructors' | 'language' | 'series' | 'duration_hours' | 'n_modules' | 'series_order') =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => put(k, e.target.value)

  const m = useMutation({
    mutationFn: () => {
      const opt = (s?: string) => (s && s.trim() ? s.trim() : undefined)
      const num = (s: string) => (s.trim() ? Number(s) : undefined)
      return api.adminCreateCourse({
        ...f, title: f.title.trim(), description: f.description.trim(), learning_objectives: opt(f.learning_objectives),
        content: opt(f.content), partner: opt(f.partner), instructors: opt(f.instructors), language: f.language.trim() || 'en',
        series: opt(f.series), duration_hours: num(f.duration_hours), n_modules: num(f.n_modules),
        series_order: opt(f.series) ? num(f.series_order) : undefined,
      })
    },
    onSuccess: (c) => {
      toast.success(`Đã thêm “${c.title}” · vector #${c.vector_index} · ${c.index.chunks.length}/6 chunk đã đánh chỉ mục`)
      for (const k of [['admin', 'courses'], ['courses'], ['facets']]) qc.invalidateQueries({ queryKey: k })
      close()
    },
    onError: (e) => { const a = toApiError(e); setErrs(a.fieldErrors); toast.error(a.message) },
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const v: Errors = {}
    if (f.title.trim().length < 3) v.title = 'Tên khóa học tối thiểu 3 ký tự'
    if (f.description.trim().length < 20) v.description = 'Mô tả tối thiểu 20 ký tự'
    if (f.duration_hours && !(Number(f.duration_hours) > 0)) v.duration_hours = 'Số giờ phải > 0'
    if (f.n_modules && !(Number.isInteger(Number(f.n_modules)) && Number(f.n_modules) >= 1)) v.n_modules = 'Số nguyên ≥ 1'
    if (f.series?.trim() && !(Number.isInteger(Number(f.series_order)) && Number(f.series_order) >= 1)) v.series_order = 'Nhập thứ tự trong chuỗi (≥ 1)'
    setErrs(v)
    if (!Object.keys(v).length) m.mutate()
  }

  return (
    <Drawer open={open} onClose={close} busy={m.isPending} icon={<BookPlus />} width="max-w-2xl"
      title="Add course" info="Khóa mới được đánh chỉ mục BM25 + BGE-M3 ngay khi lưu và tham gia gợi ý; mô hình không cần huấn luyện lại."
      footer={<>
        <span className="mr-auto text-xs text-slate-500"><span className="font-semibold tnum text-slate-700">{nChunks}/6</span> recommender fields filled</span>
        <Button variant="ghost" onClick={close} disabled={m.isPending}>Cancel</Button>
        <Button type="submit" form="create-course" loading={m.isPending}>{m.isPending ? 'Indexing…' : <><BookPlus className="h-4 w-4" />Create course</>}</Button>
      </>}>
      <form id="create-course" onSubmit={submit} noValidate>
        <div className="mb-6 rounded-xl border border-slate-200/80 bg-slate-50/60 p-4">
          <p className="mb-3 flex items-center gap-1.5 text-[13px] font-semibold text-slate-700">
            Recommender input<InfoTip align="start">6 chunk văn bản mô hình dùng để so khớp khóa với hồ sơ người học. Càng điền đủ, khóa càng được ghép đúng.</InfoTip>
          </p>
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
            {CHUNKS.map((c) => {
              const ok = c.filled(f)
              return (
                <div key={c.key} className={clsx('flex flex-col items-center gap-1 rounded-lg border px-2 py-2 text-center transition-colors',
                  ok ? 'border-brand-200 bg-white text-brand-700' : 'border-dashed border-slate-300 text-slate-400')}>
                  <span className={clsx('flex h-5 w-5 items-center justify-center rounded-full', ok ? 'bg-brand-600 text-white' : 'bg-slate-200 text-slate-400')}><Check className="h-3 w-3" /></span>
                  <span className="text-2xs font-medium leading-tight">{c.label}</span>
                </div>
              )
            })}
          </div>
        </div>

        <FormSection title="Basics">
          <Field label="Title" required error={errs.title}><input className={inputCls} value={f.title} onChange={txt('title')} placeholder="e.g. Applied Machine Learning with Python" autoFocus /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Level" required error={errs.level}>
              <select className={selectCls} value={f.level} onChange={(e) => put('level', e.target.value as CourseLevel)}>
                {(Object.keys(LEVEL_LABEL) as CourseLevel[]).map((l) => <option key={l} value={l}>{LEVEL_LABEL[l]}</option>)}
              </select>
            </Field>
            <Field label="Language" error={errs.language}><input className={inputCls} value={f.language} onChange={txt('language')} placeholder="en" maxLength={10} /></Field>
            <Field label="Partner / provider" error={errs.partner}><input className={inputCls} value={f.partner} onChange={txt('partner')} placeholder="University or organization" /></Field>
            <Field label="Instructors" error={errs.instructors} info="Nhiều giảng viên thì phân cách bằng dấu ;"><input className={inputCls} value={f.instructors} onChange={txt('instructors')} placeholder="Jane Doe; John Smith" /></Field>
            <Field label="Duration (hours)" error={errs.duration_hours}><input className={inputCls} type="number" min={0} step="0.5" value={f.duration_hours} onChange={txt('duration_hours')} placeholder="12" /></Field>
            <Field label="Modules" error={errs.n_modules}><input className={inputCls} type="number" min={1} step={1} value={f.n_modules} onChange={txt('n_modules')} placeholder="4" /></Field>
          </div>
        </FormSection>

        <FormSection title="Content" info="Ba trường văn bản này là chunk Description, Objectives và Syllabus của mô hình.">
          <Field label="Description" required error={errs.description} info="Tối thiểu 20 ký tự: khóa học nói về gì, dành cho ai.">
            <textarea className={textareaCls} rows={4} value={f.description} onChange={txt('description')} placeholder="What the course covers and who it is for…" />
          </Field>
          <Field label="Learning objectives" error={errs.learning_objectives}><textarea className={textareaCls} rows={3} value={f.learning_objectives} onChange={txt('learning_objectives')} placeholder="What learners will be able to do after the course…" /></Field>
          <Field label="Syllabus" error={errs.content}><textarea className={textareaCls} rows={4} value={f.content} onChange={txt('content')} placeholder="Module 1 … Module 2 …" /></Field>
        </FormSection>

        <FormSection title="Skills">
          <Field label="Skills gained" error={errs.skills} info="Kỹ năng người học nhận được khi hoàn thành khóa. Nhấn Enter hoặc dấu phẩy để thêm.">
            <TagInput value={f.skills} onChange={(v) => put('skills', v)} suggestions={sug.skills} placeholder="Python Programming, Data Analysis…" max={40} />
          </Field>
          <Field label="Required skills" error={errs.required_skills} info="Khóa chỉ được gợi ý khi người học đã có đủ các kỹ năng này (từ khóa đã hoàn thành). Để trống nếu không yêu cầu.">
            <TagInput value={f.required_skills} onChange={(v) => put('required_skills', v)} suggestions={sug.skills} placeholder="Để trống nếu không yêu cầu" max={40} />
          </Field>
        </FormSection>

        <FormSection title="Classification">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Domains" error={errs.domains}><TagInput value={f.domains} onChange={(v) => put('domains', v)} suggestions={sug.domains} placeholder="Data Science" max={5} /></Field>
            <Field label="Subdomains" error={errs.subdomains}><TagInput value={f.subdomains} onChange={(v) => put('subdomains', v)} suggestions={sug.subdomains} placeholder="Machine Learning" max={8} /></Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-[1fr_140px]">
            <Field label="Series" error={errs.series} info="Khóa thứ N > 1 chỉ được gợi ý khi người học đã học khóa N − 1 của chuỗi. Để trống nếu khóa không thuộc chuỗi.">
              <input className={inputCls} list="series-options" value={f.series} onChange={txt('series')} placeholder="Không thuộc chuỗi" />
              <datalist id="series-options">{sug.series.map((s) => <option key={s} value={s} />)}</datalist>
            </Field>
            <Field label="Order" error={errs.series_order}><input className={inputCls} type="number" min={1} step={1} value={f.series_order} onChange={txt('series_order')} disabled={!f.series?.trim()} placeholder="1" /></Field>
          </div>
        </FormSection>

        <FormSection title="Visibility">
          <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 px-4 py-3 transition-colors hover:border-slate-300">
            <span className="flex items-center gap-1.5 text-sm font-medium text-slate-800">
              <label htmlFor="course-visible" className="cursor-pointer">Visible in catalog and recommendations</label>
              <InfoTip side="top" align="start">Tắt để lưu khóa ở trạng thái ẩn; bật lại sau ở tab Courses.</InfoTip>
            </span>
            <label className="relative inline-flex shrink-0 cursor-pointer">
              <input id="course-visible" type="checkbox" className="peer sr-only" checked={f.is_active} onChange={(e) => put('is_active', e.target.checked)} />
              <span className="h-5 w-9 rounded-full bg-slate-300 transition-colors peer-checked:bg-brand-600 peer-focus-visible:ring-2 peer-focus-visible:ring-brand-500/40" />
              <span className="absolute left-0.5 top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform peer-checked:translate-x-4" />
            </label>
          </div>
        </FormSection>
      </form>
    </Drawer>
  )
}
