import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useAuth } from '@/hooks/useAuth'
import { Button, Field, InfoTip, inputCls } from '@/components/ui'
import { Logo } from '@/layouts/AppLayout'

function Shell({ title, subtitle, children, aside }: { title: string; subtitle?: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="grid min-h-screen bg-white lg:grid-cols-[1fr_minmax(0,560px)]">
      <div className="flex flex-col px-6 py-6 sm:px-10">
        <Logo />
        <div className="mx-auto flex w-full max-w-[360px] flex-1 flex-col justify-center py-12">
          <h1 className="text-[28px] font-extrabold tracking-tight text-ink">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>}
          <div className="mt-8">{children}</div>
        </div>
      </div>
      <div className="relative isolate hidden overflow-hidden p-10 lg:flex lg:flex-col lg:justify-center" style={{ backgroundImage: "linear-gradient(140deg, #002f75 0%, #0056d2 55%, #2f8cff 100%)" }}>
        <span className="absolute -right-20 -top-20 -z-10 h-72 w-72 rounded-full bg-white/10" />
        <span className="absolute -bottom-24 -left-10 -z-10 h-72 w-72 rounded-full bg-sky-300/20" />
        <div className="rounded-2xl bg-white p-6 shadow-lift">{aside}</div>
      </div>
    </div>
  )
}

export function Login() {
  const { accept } = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as { state?: { from?: string } }
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const demo = useQuery({ queryKey: ['demo-accounts'], queryFn: api.demoAccounts, retry: false })
  const go = (u: { role: string }) => nav(loc.state?.from ?? (u.role === 'admin' ? '/admin' : '/recommendations'), { replace: true })

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null); setBusy(true)
    try { const t = await api.login(email, password); accept(t); go(t.user) } catch (x) { setErr(toApiError(x).message) } finally { setBusy(false) }
  }
  const demoLogin = async (id: number) => {
    setErr(null); setBusy(true)
    try { const t = await api.demoLogin(id); accept(t); go(t.user) } catch (x) { setErr(toApiError(x).message) } finally { setBusy(false) }
  }

  return (
    <Shell title="Log in" subtitle="Continue your personalized learning path."
      aside={
        <div className="mx-auto w-full max-w-md">
          <p className="mb-1 flex items-center gap-1.5 text-[15px] font-bold text-ink">Demo accounts
            <InfoTip>Người học thật từ bộ dữ liệu, hồ sơ (ngành, mục tiêu nghề, sở thích) khớp với lịch sử học. Nhấn để đăng nhập ngay.</InfoTip>
          </p>
          <p className="mb-4 text-[13px] text-slate-500">Click an account to log in instantly.</p>
          <div className="space-y-2.5">
            {demo.isLoading && <p className="rounded-xl border border-slate-200/80 px-4 py-3 text-[13px] text-slate-400">Loading…</p>}
            {demo.isError && <p className="rounded-xl border border-slate-200/80 px-4 py-3 text-[13px] text-slate-400">Backend unreachable.</p>}
            {demo.data?.accounts.map((a, i) => (
              <button key={a.user_id} disabled={!demo.data.demo_login_enabled || busy} onClick={() => demoLogin(a.user_id)}
                className="group flex w-full items-center gap-3.5 rounded-xl border border-slate-200/80 bg-white px-4 py-3.5 text-left shadow-card transition-all hover:-translate-y-px hover:border-brand-300 hover:shadow-lift disabled:pointer-events-none disabled:opacity-50">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-sm font-bold tnum text-brand-700 ring-1 ring-brand-100">{i + 1}</span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[14px] font-semibold text-ink">{a.label}</span>
                  <span className="mt-0.5 block truncate text-[13px] text-slate-600">{a.field_of_study} <span className="text-slate-300">→</span> {a.career_goal}</span>
                  <span className="mt-0.5 block truncate text-xs text-slate-400">{a.n_history} courses learned · {a.interests.split('; ').join(', ')}</span>
                </span>
                <ArrowUpRight className="h-4 w-4 shrink-0 text-slate-300 transition-colors group-hover:text-brand-600" />
              </button>
            ))}
          </div>
          {demo.data && !demo.data.demo_login_enabled && <p className="mt-3 text-xs text-slate-400">{demo.data.password_hint}</p>}
        </div>
      }>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email"><input className={inputCls} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></Field>
        <Field label="Password"><input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {err && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-[13px] text-rose-700">{err}</p>}
        <Button type="submit" className="w-full" size="lg" loading={busy}>Log in</Button>
      </form>
      <p className="mt-6 text-center text-[13px] text-slate-500">No account? <Link to="/register" className="font-semibold text-brand-600 hover:underline">Sign up</Link></p>
    </Shell>
  )
}

export function Register() {
  const { accept } = useAuth()
  const nav = useNavigate()
  const [f, setF] = useState({ full_name: '', email: '', password: '', confirm: '' })
  const [errs, setErrs] = useState<Record<string, string>>({})
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null)
    const v: Record<string, string> = {}
    if (f.full_name.trim().length < 2) v.full_name = 'Vui lòng nhập họ tên'
    if (f.password.length < 8) v.password = 'Tối thiểu 8 ký tự'
    else if (!/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) v.password = 'Cần có cả chữ và số'
    if (f.confirm !== f.password) v.confirm = 'Mật khẩu nhập lại không khớp'
    setErrs(v)
    if (Object.keys(v).length) return
    setBusy(true)
    try { accept(await api.register(f.full_name, f.email, f.password)); nav('/profile?onboarding=1', { replace: true }) }
    catch (x) { const a = toApiError(x); setErr(a.message); setErrs(a.fieldErrors) } finally { setBusy(false) }
  }

  return (
    <Shell title="Create account" subtitle="Get a personalized learning path in two minutes."
      aside={
        <ol className="mx-auto w-full max-w-md space-y-7">
          {[['User Profile', 'Field of Study, Interests, Career Goal'], ['Semantic Representation', 'BGE-M3 · 1,024-d vector'], ['Explainable Recommendations', 'Top-K with reasons']].map(([t, d], i) => (
            <li key={t} className="flex gap-4">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white text-xs font-semibold tnum text-slate-700 ring-1 ring-slate-200">{i + 1}</span>
              <div><p className="text-sm font-medium text-slate-900">{t}</p><p className="mt-0.5 text-[13px] text-slate-500">{d}</p></div>
            </li>
          ))}
        </ol>
      }>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Full name" error={errs.full_name} required><input className={inputCls} value={f.full_name} onChange={set('full_name')} autoComplete="name" /></Field>
        <Field label="Email" error={errs.email} required><input className={inputCls} type="email" value={f.email} onChange={set('email')} autoComplete="email" required /></Field>
        <Field label="Password" error={errs.password} hint="At least 8 characters, letters and numbers" required><input className={inputCls} type="password" value={f.password} onChange={set('password')} autoComplete="new-password" /></Field>
        <Field label="Confirm password" error={errs.confirm} required><input className={inputCls} type="password" value={f.confirm} onChange={set('confirm')} autoComplete="new-password" /></Field>
        {err && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-[13px] text-rose-700">{err}</p>}
        <Button type="submit" className="w-full" size="lg" loading={busy}>Create account<ArrowRight className="h-4 w-4" /></Button>
      </form>
      <p className="mt-6 text-center text-[13px] text-slate-500">Already have an account? <Link to="/login" className="font-semibold text-brand-600 hover:underline">Log in</Link></p>
    </Shell>
  )
}
