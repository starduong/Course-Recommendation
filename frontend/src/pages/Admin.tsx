import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Check, Eye, EyeOff, Lock, RefreshCw, Search, Shield, ShieldCheck, ShieldOff, Unlock, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useToast } from '@/hooks/useToast'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LevelBadge, ListSkeleton, Menu, PageHeader, Pagination, Skeleton, Stat, StatGroup, StatusDot, Tabs, UnderlineTabs, clsx, fmt, inputCls } from '@/components/ui'

type Tab = 'overview' | 'users' | 'courses' | 'activity' | 'system'
const th = 'px-3 py-2.5 text-left text-xs font-medium text-slate-400'
const td = 'px-3 py-3'
const tooltipStyle = { borderRadius: 8, border: '1px solid #e2e8f0', fontSize: 12, boxShadow: '0 4px 12px -2px rgba(15,23,42,.08)' }

export default function Admin() {
  const [sp, setSp] = useSearchParams()
  const tab = (sp.get('tab') as Tab) ?? 'overview'
  return (
    <div>
      <PageHeader title="Administration" icon={<Shield />}
        action={<Tabs value={tab} onChange={(v) => setSp({ tab: v })} items={[{ value: 'overview', label: 'Overview' }, { value: 'users', label: 'Users' }, { value: 'courses', label: 'Courses' }, { value: 'activity', label: 'Activity' }, { value: 'system', label: 'System' }]} />} />
      {tab === 'overview' && <Overview />}
      {tab === 'users' && <UsersTab />}
      {tab === 'courses' && <CoursesTab />}
      {tab === 'activity' && <ActivityTab />}
      {tab === 'system' && <SystemTab />}
    </div>
  )
}

function Overview() {
  const q = useQuery({ queryKey: ['admin', 'stats'], queryFn: api.adminStats, refetchInterval: 30_000 })
  if (q.isLoading) return <div className="space-y-6"><Skeleton className="h-[104px]" /><div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-64" /><Skeleton className="h-64" /></div></div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const s = q.data!
  return (
    <div className="space-y-6">
      <StatGroup>
        <Stat label="Users" value={fmt.num(s.users.total)} hint={`${s.users.web} web · ${fmt.num(s.users.dataset)} dataset`} />
        <Stat label="Courses" value={s.courses.total} hint={`${s.courses.active} visible`} />
        <Stat label="Searches" value={fmt.num(s.searches.total)} hint={`avg ${s.searches.avg_latency_ms.toFixed(0)} ms`} />
        <Stat label="Recommendation Runs" value={fmt.num(s.recommendations.runs)} hint={`avg ${s.recommendations.avg_latency_ms.toFixed(0)} ms`} />
      </StatGroup>
      <div className="grid gap-6 lg:grid-cols-2">
        <DayChart title="Searches" data={s.searches.by_day} />
        <DayChart title="Recommendation Runs" data={s.recommendations.by_day} />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card><CardHeader title="Top Queries" />
          <ol className="divide-y divide-slate-100">{s.searches.top_queries.length === 0 && <li><EmptyState title="No data" /></li>}
            {s.searches.top_queries.map((x) => <li key={x.query} className="flex justify-between gap-3 px-5 py-2.5 text-[13px]"><span className="truncate text-slate-700">{x.query}</span><span className="font-medium tnum text-slate-900">{x.count}</span></li>)}</ol>
        </Card>
        <Card><CardHeader title="Most Recommended" />
          <ol className="divide-y divide-slate-100">{s.recommendations.top_courses.length === 0 && <li><EmptyState title="No data" /></li>}
            {s.recommendations.top_courses.map((x) => <li key={x.id} className="flex justify-between gap-3 px-5 py-2.5 text-[13px]"><Link to={`/courses/${x.id}`} className="truncate text-slate-700 hover:text-brand-700">{x.title}</Link><span className="font-medium tnum text-slate-900">{x.count}</span></li>)}</ol>
        </Card>
        <Card><CardHeader title="Data" />
          <dl className="divide-y divide-slate-100 text-[13px]">
            {([['Interactions', s.interactions.total], ['Created on web', s.interactions.web], ['Completed', s.interactions.completed], ['Not Learned', s.interactions.not_learned], ['Profiles with vector', s.users.with_profile_vector], ['Administrators', s.users.admins]] as [string, number][]).map(([l, v]) => (
              <div key={l} className="flex justify-between px-5 py-2.5"><dt className="text-slate-500">{l}</dt><dd className="font-medium tnum text-slate-900">{fmt.num(v)}</dd></div>
            ))}
          </dl>
          <div className="border-t border-slate-100 px-5 py-4"><p className="mb-2 text-xs text-slate-400">Events</p><div className="flex flex-wrap gap-1.5">{s.events.map((e) => <Badge key={e.event_type}>{e.event_type}<span className="tnum text-slate-400">{e.count}</span></Badge>)}</div></div>
        </Card>
      </div>
    </div>
  )
}

function DayChart({ title, data }: { title: string; data: { date: string; count: number }[] }) {
  return (
    <Card><CardHeader title={title} meta="last 14 days" />
      <div className="h-56 px-3 py-4">{data.length === 0 ? <EmptyState title="No data" /> : (
        <ResponsiveContainer>
          <BarChart data={data} margin={{ left: 0, right: 8 }}>
            <CartesianGrid vertical={false} stroke="#f1f5f9" />
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#94a3b8' }} tickFormatter={(d) => d.slice(5)} axisLine={false} tickLine={false} />
            <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} width={32} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: '#f8fafc' }} contentStyle={tooltipStyle} />
            <Bar isAnimationActive={false} dataKey="count" name={title} fill="#0056d2" radius={[4, 4, 0, 0]} maxBarSize={20} />
          </BarChart>
        </ResponsiveContainer>
      )}</div>
    </Card>
  )
}

function SearchBox({ value, onChange, onSubmit, placeholder }: { value: string; onChange: (v: string) => void; onSubmit: () => void; placeholder: string }) {
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit() }} className="relative w-full max-w-xs">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input className={clsx(inputCls, '!py-1.5 pl-9 text-[13px]')} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </form>
  )
}

function UsersTab() {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [kind, setKind] = useState<'' | 'web' | 'dataset'>('')
  const [applied, setApplied] = useState('')
  const qc = useQueryClient()
  const toast = useToast()
  const list = useQuery({ queryKey: ['admin', 'users', page, applied, kind], queryFn: () => api.adminUsers({ page, q: applied || undefined, kind: kind || undefined }), placeholderData: keepPreviousData })
  const upd = useMutation({
    mutationFn: ({ id, body }: { id: number; body: { role?: string; is_active?: boolean } }) => api.adminUpdateUser(id, body),
    onSuccess: () => { toast.success('Đã cập nhật người dùng'); qc.invalidateQueries({ queryKey: ['admin', 'users'] }) },
    onError: (e) => toast.error(toApiError(e).message),
  })
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-slate-100 px-5">
        <UnderlineTabs value={kind} onChange={(v) => { setKind(v); setPage(1) }} items={[{ value: '', label: 'All' }, { value: 'web', label: 'Web' }, { value: 'dataset', label: 'Dataset' }]} />
        <div className="flex flex-1 items-center justify-end gap-3 py-2">
          <SearchBox value={q} onChange={setQ} onSubmit={() => { setApplied(q); setPage(1) }} placeholder="Email or name…" />
          <span className="hidden text-xs tnum text-slate-400 sm:block">{fmt.num(list.data?.total)}</span>
        </div>
      </div>
      {list.isLoading ? <ListSkeleton /> : list.isError ? <ErrorState error={list.error} /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
          <thead className="border-b border-slate-100"><tr><th className={clsx(th, 'pl-5')}>User</th><th className={th}>Source</th><th className={th}>Role</th><th className={clsx(th, 'text-right')}>Interactions</th><th className={th}>Last login</th><th className={th}>Status</th><th className="w-12" /></tr></thead>
          <tbody className="divide-y divide-slate-100">{list.data!.items.map((u) => (
            <tr key={u.id} className="transition-colors hover:bg-slate-50/70">
              <td className={clsx(td, 'pl-5')}><p className="font-medium text-slate-800">{u.full_name}</p><p className="text-xs text-slate-400">{u.email}</p></td>
              <td className={clsx(td, 'text-[13px] text-slate-500')}>{u.is_dataset_user ? <span className="tnum">Dataset #{u.dataset_user_id}</span> : 'Web'}</td>
              <td className={td}>{u.role === 'admin' ? <Badge color="violet">Admin</Badge> : <span className="text-[13px] text-slate-500">User</span>}</td>
              <td className={clsx(td, 'text-right text-[13px] tnum text-slate-600')}>{u.n_interactions}</td>
              <td className={clsx(td, 'text-[13px] tnum text-slate-500')}>{fmt.datetime(u.last_login_at)}</td>
              <td className={td}>{u.is_active ? <StatusDot tone="green">Active</StatusDot> : <StatusDot tone="rose">Locked</StatusDot>}</td>
              <td className={clsx(td, 'pr-3 text-right')}>
                <Menu items={[
                  { label: u.role === 'admin' ? 'Revoke admin' : 'Make admin', icon: u.role === 'admin' ? <ShieldOff /> : <ShieldCheck />, onClick: () => upd.mutate({ id: u.id, body: { role: u.role === 'admin' ? 'user' : 'admin' } }) },
                  { label: u.is_active ? 'Lock account' : 'Unlock account', icon: u.is_active ? <Lock /> : <Unlock />, danger: u.is_active, onClick: () => upd.mutate({ id: u.id, body: { is_active: !u.is_active } }) },
                ]} />
              </td>
            </tr>))}</tbody>
        </table></div>
      )}
      {list.data && <div className="pb-5"><Pagination page={page} pages={list.data.pages} onChange={setPage} /></div>}
    </Card>
  )
}

function CoursesTab() {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [applied, setApplied] = useState('')
  const qc = useQueryClient()
  const toast = useToast()
  const list = useQuery({ queryKey: ['admin', 'courses', page, applied], queryFn: () => api.adminCourses({ page, q: applied || undefined }), placeholderData: keepPreviousData })
  const upd = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => api.adminUpdateCourse(id, active),
    onSuccess: (_, v) => { toast.success(v.active ? 'Đã hiển thị khóa học' : 'Đã ẩn khóa học – sẽ không xuất hiện trong tìm kiếm / gợi ý'); qc.invalidateQueries({ queryKey: ['admin', 'courses'] }); qc.invalidateQueries({ queryKey: ['courses'] }) },
    onError: (e) => toast.error(toApiError(e).message),
  })
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-2.5">
        <SearchBox value={q} onChange={setQ} onSubmit={() => { setApplied(q); setPage(1) }} placeholder="Course title…" />
        <span className="text-xs tnum text-slate-400">{list.data?.total} courses</span>
      </div>
      {list.isLoading ? <ListSkeleton /> : list.isError ? <ErrorState error={list.error} /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
          <thead className="border-b border-slate-100"><tr><th className={clsx(th, 'pl-5')}>Vector #</th><th className={th}>Course</th><th className={th}>Level</th><th className={clsx(th, 'text-right')}>Interactions</th><th className={clsx(th, 'text-right')}>Recommended</th><th className={th}>Status</th><th className="w-20" /></tr></thead>
          <tbody className="divide-y divide-slate-100">{list.data!.items.map((c) => (
            <tr key={c.id} className={clsx('transition-colors hover:bg-slate-50/70', !c.is_active && 'opacity-60')}>
              <td className={clsx(td, 'pl-5 font-mono text-xs tnum text-slate-400')}>{c.vector_index}</td>
              <td className={clsx(td, 'max-w-md')}><Link to={`/courses/${c.id}`} className="block truncate font-medium text-slate-800 hover:text-brand-700">{c.title}</Link><p className="truncate text-xs text-slate-400">{c.partner} · {c.course_key}</p></td>
              <td className={td}><LevelBadge level={c.level} /></td>
              <td className={clsx(td, 'text-right text-[13px] tnum text-slate-600')}>{fmt.num(c.n_interactions)}</td>
              <td className={clsx(td, 'text-right text-[13px] tnum text-slate-600')}>{fmt.num(c.n_recommended)}</td>
              <td className={td}>{c.is_active ? <StatusDot tone="green">Visible</StatusDot> : <StatusDot tone="slate">Hidden</StatusDot>}</td>
              <td className={clsx(td, 'pr-5 text-right')}><Button size="sm" variant="ghost" onClick={() => upd.mutate({ id: c.id, active: !c.is_active })}>{c.is_active ? <><EyeOff className="h-3.5 w-3.5" />Hide</> : <><Eye className="h-3.5 w-3.5" />Show</>}</Button></td>
            </tr>))}</tbody>
        </table></div>
      )}
      {list.data && <div className="pb-5"><Pagination page={page} pages={list.data.pages} onChange={setPage} /></div>}
    </Card>
  )
}

function ActivityTab() {
  const [kind, setKind] = useState<'searches' | 'recommendations'>('searches')
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['admin', 'activity', kind, page], queryFn: () => api.adminActivity(kind, page), placeholderData: keepPreviousData })
  const cols = kind === 'searches' ? [['user', 'User'], ['query', 'Query'], ['mode', 'Mode'], ['n_results', 'Results'], ['latency_ms', 'ms'], ['created_at', 'Time']]
    : [['user', 'User'], ['preset', 'Preset'], ['n_history', 'History'], ['n_candidates', 'Candidates'], ['has_profile_vector', 'Profile vector'], ['ncf_available', 'NCF'], ['latency_ms', 'ms'], ['created_at', 'Time']]
  const cell = (k: string, v: unknown) => k === 'created_at' ? fmt.datetime(v as string) : k === 'latency_ms' ? (v as number).toFixed(1)
    : typeof v === 'boolean' ? (v ? <Check className="h-4 w-4 text-emerald-600" aria-label="Yes" /> : <X className="h-4 w-4 text-slate-300" aria-label="No" />) : String(v ?? '—')
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-5">
        <UnderlineTabs value={kind} onChange={(v) => { setKind(v); setPage(1) }} items={[{ value: 'searches', label: 'Searches' }, { value: 'recommendations', label: 'Recommendations' }]} />
        <span className="text-xs tnum text-slate-400">{fmt.num(q.data?.total)} records</span>
      </div>
      {q.isLoading ? <ListSkeleton /> : q.isError ? <ErrorState error={q.error} /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-[13px]">
          <thead className="border-b border-slate-100"><tr>{cols.map(([k, l], i) => <th key={k} className={clsx(th, i === 0 && 'pl-5')}>{l}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{q.data!.items.map((r) => (
            <tr key={String(r.id)} className="transition-colors hover:bg-slate-50/70">
              {cols.map(([k], i) => <td key={k} className={clsx('px-3 py-2.5 text-slate-600', i === 0 && 'pl-5 text-slate-800', k === 'query' && 'max-w-md truncate', ['latency_ms', 'created_at', 'n_results', 'n_history', 'n_candidates'].includes(k) && 'tnum')}>{cell(k, r[k])}</td>)}
            </tr>))}</tbody>
        </table></div>
      )}
      {q.data && <div className="pb-5"><Pagination page={page} pages={q.data.pages} onChange={setPage} /></div>}
    </Card>
  )
}

/** Tên trong parity_report.json là tên notebook – hiển thị bằng tên chuẩn tiếng Anh. */
const PARITY_NAME: Record<string, string> = { BM25: 'BM25', BGE: 'BGE', 'Chuyen tiep': 'Markov Order-1', 'Ho so': 'User Profile (BGE)' }

function SystemTab() {
  const q = useQuery({ queryKey: ['admin', 'system'], queryFn: api.adminSystem })
  const qc = useQueryClient()
  const toast = useToast()
  const reload = useMutation({ mutationFn: api.adminReload, onSuccess: (d) => { qc.setQueryData(['admin', 'system'], d); toast.success('Đã nạp lại engine') }, onError: (e) => toast.error(toApiError(e).message) })
  if (q.isLoading) return <div className="space-y-6"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const s = q.data!
  const mf = s.engine.manifest
  return (
    <div className="space-y-6">
      <div className="grid gap-px overflow-hidden rounded-xl border border-slate-200/80 bg-slate-100 shadow-card md:grid-cols-3">
        <Health title="PostgreSQL + pgvector" ok={s.database.ok} lines={[`${s.database.server} / ${s.database.name}`, s.database.info, s.database.vector_check_max_abs_diff == null ? "Vector check: —" : s.database.vector_check_max_abs_diff === 0 ? "Vectors = artifact (|Δ| = 0)" : `Vectors ≠ artifact (|Δ| = ${s.database.vector_check_max_abs_diff.toExponential(1)})`]} />
        <Health title="Recommendation engine" ok={s.engine.ok} lines={[s.engine.error ?? `Artifacts ${mf?.version}`, `Loaded ${s.engine.loaded_at ? new Date(s.engine.loaded_at * 1000).toLocaleString('vi-VN') : '—'}`]} />
        <Health title="Embedding model" ok={s.encoder.ready} lines={[s.encoder.model, s.encoder.error ?? (s.encoder.load_seconds ? `Loaded in ${s.encoder.load_seconds.toFixed(1)} s` : 'Loading…')]} />
      </div>
      <ManualTestCard />
      <Card className="overflow-hidden">
        <CardHeader title="Notebook reproducibility" info="scripts/verify_notebook_parity.py – chạy lại cùng giao thức đánh giá với artifacts của backend." />
        {!s.parity ? <EmptyState title="No report yet" description={<>Run <code className="rounded bg-slate-100 px-1 font-mono text-xs">python -m scripts.verify_notebook_parity --profile</code></>} /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-[13px]">
            <thead className="border-b border-slate-100"><tr><th className={clsx(th, 'pl-5')}>Method</th><th className={th}>Split</th><th className={clsx(th, 'text-right')}>nDCG@10 backend</th><th className={clsx(th, 'text-right')}>nDCG@10 notebook</th><th className={clsx(th, 'text-right')}>HR@10 backend / nb</th><th className={clsx(th, 'text-right')}>MRR backend / nb</th><th className={clsx(th, 'pr-5 text-right')}>|Δ nDCG|</th></tr></thead>
            <tbody className="divide-y divide-slate-100 font-mono text-xs tnum text-slate-600">{s.parity.map((p) => (
              <tr key={p.method}>
                <td className="py-2.5 pl-5 pr-3 font-sans text-[13px] font-medium text-slate-800" title={`notebook: ${p.method}`}>{PARITY_NAME[p.method] ?? p.method}</td>
                <td className="px-3 py-2.5 font-sans text-[13px] text-slate-500">{p.split}</td>
                <td className="px-3 py-2.5 text-right">{p['nDCG@10'].toFixed(4)}</td><td className="px-3 py-2.5 text-right">{p['nDCG@10_notebook'].toFixed(4)}</td>
                <td className="px-3 py-2.5 text-right">{p['HR@10'].toFixed(4)} / {p['HR@10_notebook'].toFixed(4)}</td>
                <td className="px-3 py-2.5 text-right">{p.MRR.toFixed(4)} / {p.MRR_notebook.toFixed(4)}</td>
                <td className="py-2.5 pl-3 pr-5 text-right"><Badge color={p['abs_diff_nDCG@10'] <= 0.001 ? 'green' : 'amber'}>{p['abs_diff_nDCG@10'].toFixed(4)}</Badge></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <CardHeader title="Model registry" action={<Button size="sm" variant="outline" loading={reload.isPending} onClick={() => reload.mutate()}>{!reload.isPending && <RefreshCw className="h-3.5 w-3.5" />}Reload engine</Button>} />
          <table className="w-full text-[13px]"><tbody className="divide-y divide-slate-100">{s.model_registry.map((m) => (
            <tr key={m.name}><td className="py-2.5 pl-5 pr-3 font-medium text-slate-800">{m.name}</td><td className="px-3 py-2.5 text-xs text-slate-500">{m.file_name}</td><td className="py-2.5 pl-3 pr-5 text-right font-mono text-xs text-slate-400" title={m.sha256}>{m.sha256.slice(0, 12)}…</td></tr>
          ))}</tbody></table>
        </Card>
        <Card>
          <CardHeader title="Manifest" meta={mf?.created_at} />
          <pre className="max-h-80 overflow-auto p-5 font-mono text-xs leading-relaxed text-slate-600">{JSON.stringify({ source: mf?.source, embedding: mf?.embedding, ncf: mf?.ncf, ensemble: mf?.ensemble }, null, 2)}</pre>
        </Card>
      </div>
    </div>
  )
}

/** Manual test: khóa học cuối cùng (đã chuyển Not Learned) có được gợi ý lại không – đọc từ .env (TEST_USER_n_*). */
function ManualTestCard() {
  const q = useQuery({ queryKey: ['admin', 'manual-test'], queryFn: api.adminManualTest })
  return (
    <Card className="overflow-hidden">
      <CardHeader title="Manual Recommendation Test"
        info="RECOMMENDATION_TEST_* trong backend/.env · khóa học cuối cùng của 3 người học thật được chuyển sang Not Learned · xem docs/RECOMMENDATION_MANUAL_TEST.md"
        action={<Button size="sm" variant="outline" loading={q.isFetching} onClick={() => q.refetch()}>{!q.isFetching && <RefreshCw className="h-3.5 w-3.5" />}Re-run</Button>} />
      {q.isLoading ? <ListSkeleton rows={3} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !q.data!.enabled ? (
        <EmptyState title="Disabled" description={<>Set <code className="rounded bg-slate-100 px-1 font-mono text-xs">RECOMMENDATION_TEST_ENABLED</code> and run <code className="rounded bg-slate-100 px-1 font-mono text-xs">python -m scripts.manual_rec_test apply</code></>} />
      ) : (
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-[13px]">
          <thead className="border-b border-slate-100"><tr>
            <th className={clsx(th, 'pl-5')}>Case</th><th className={th}>User</th><th className={th}>Course</th>
            <th className={th}>Status</th><th className={th}>{`In Top-${q.data!.top_n}`}</th><th className={clsx(th, 'text-right')}>Rank</th><th className={clsx(th, 'pr-5')}>Active models</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{q.data!.cases.map((c) => (
            <tr key={c.case} className="align-top">
              <td className="py-3 pl-5 pr-3 font-mono text-xs tnum text-slate-400">#{c.case}</td>
              <td className="px-3 py-3"><p className="font-mono text-xs tnum text-slate-700">id {c.user_id}</p><p className="text-xs text-slate-400">{c.email}</p></td>
              <td className="px-3 py-3"><Link to={`/courses/${c.course_id}`} className="font-medium text-slate-800 hover:text-brand-700">{c.course_title}</Link><p className="font-mono text-xs tnum text-slate-400">id {c.course_id} · {c.interaction?.date}</p></td>
              <td className="px-3 py-3">{c.interaction ? <StatusDot tone={c.interaction.status === 'not_learned' ? 'amber' : 'green'}>{c.interaction.status === 'not_learned' ? 'Not Learned' : c.interaction.status}</StatusDot> : '—'}</td>
              <td className="px-3 py-3">{c.error ? <span className="text-xs text-rose-600">{c.error}</span> : c.in_top_n ? <StatusDot tone="green">Yes</StatusDot> : <span title={c.filtered_reason ?? ''}><StatusDot tone="rose">No</StatusDot></span>}</td>
              <td className="px-3 py-3 text-right font-mono tnum">{c.rank ?? '—'}</td>
              <td className="py-3 pl-3 pr-5 text-xs text-slate-500">{c.active_components.join(' · ')}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Card>
  )
}

function Health({ title, ok, lines }: { title: string; ok: boolean; lines: string[] }) {
  return (
    <div className="min-w-0 bg-white px-5 py-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-slate-900">{title}</span>
        {ok ? <StatusDot tone="green">Online</StatusDot> : <StatusDot tone="rose">Error</StatusDot>}
      </div>
      {lines.map((l, i) => <p key={i} className="mt-1.5 truncate text-[13px] text-slate-500" title={l}>{l}</p>)}
    </div>
  )
}
