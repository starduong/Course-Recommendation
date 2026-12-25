import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookPlus, Check, Eye, EyeOff, Lock, Search, Shield, ShieldCheck, ShieldOff, Unlock, UserPlus, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useToast } from '@/hooks/useToast'
import { CreateCourseDrawer, CreateUserDrawer } from '@/components/AdminForms'
import { PerformanceTab } from '@/components/AdminPerformance'
import { Badge, Button, Card, ErrorState, InfoTip, LevelBadge, ListSkeleton, Menu, PageHeader, Pagination, StatusDot, Tabs, UnderlineTabs, clsx, fmt, inputCls } from '@/components/ui'

type Tab = 'users' | 'courses' | 'activity' | 'performance'
const th = 'px-3 py-2.5 text-left text-xs font-medium text-slate-400'
const td = 'px-3 py-3'

export default function Admin() {
  const [sp, setSp] = useSearchParams()
  const t = sp.get('tab') as Tab | null
  const tab: Tab = t === 'courses' || t === 'activity' || t === 'performance' ? t : 'users'
  return (
    <div>
      <PageHeader title="Administration" icon={<Shield />}
        action={<Tabs value={tab} onChange={(v) => setSp({ tab: v })} items={[{ value: 'users', label: 'Users' }, { value: 'courses', label: 'Courses' }, { value: 'activity', label: 'Activity' }, { value: 'performance', label: 'Performance' }]} />} />
      {tab === 'users' && <UsersTab />}
      {tab === 'courses' && <CoursesTab />}
      {tab === 'activity' && <ActivityTab />}
      {tab === 'performance' && <PerformanceTab />}
    </div>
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
  const [adding, setAdding] = useState(false)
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
          <Button size="sm" onClick={() => setAdding(true)}><UserPlus className="h-3.5 w-3.5" />Add user</Button>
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
      <CreateUserDrawer open={adding} onClose={() => setAdding(false)} />
    </Card>
  )
}

function CoursesTab() {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [applied, setApplied] = useState('')
  const [adding, setAdding] = useState(false)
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
        <div className="flex items-center gap-3">
          <span className="text-xs tnum text-slate-400">{fmt.num(list.data?.total)} courses</span>
          <Button size="sm" onClick={() => setAdding(true)}><BookPlus className="h-3.5 w-3.5" />Add course</Button>
        </div>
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
      <CreateCourseDrawer open={adding} onClose={() => setAdding(false)} />
    </Card>
  )
}

function ActivityTab() {
  const [kind, setKind] = useState<'recommendations'>('recommendations')
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['admin', 'activity', kind, page], queryFn: () => api.adminActivity(kind, page), placeholderData: keepPreviousData })
  const cols: [string, React.ReactNode][] = [['user', 'User'], ['preset', 'Preset'], ['n_history', 'History'], ['n_candidates', 'Candidates'], ['has_profile_vector', 'Profile vector'],
    ['rank_ms', <span key="ms" className="inline-flex items-center gap-1">ms<InfoTip align="end">Thời gian engine xếp hạng (Markov, BM25, BGE-M3, XGBoost, z, λ, lọc), không gồm tạo câu Why this course. Lượt cũ trước 25/12/2026 không có số tách nên hiện —. Chi tiết ở tab Performance.</InfoTip></span>], ['created_at', 'Time']]
  const cell = (k: string, v: unknown) => k === 'created_at' ? fmt.datetime(v as string) : k === 'rank_ms' ? (v == null ? <span className="text-slate-300">—</span> : (v as number).toFixed(1))
    : typeof v === 'boolean' ? (v ? <Check className="h-4 w-4 text-emerald-600" aria-label="Yes" /> : <X className="h-4 w-4 text-slate-300" aria-label="No" />) : String(v ?? '—')
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-5">
        <UnderlineTabs value={kind} onChange={(v) => { setKind(v); setPage(1) }} items={[{ value: 'recommendations', label: 'Recommendations' }]} />
        <span className="text-xs tnum text-slate-400">{fmt.num(q.data?.total)} records</span>
      </div>
      {q.isLoading ? <ListSkeleton /> : q.isError ? <ErrorState error={q.error} /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-[13px]">
          <thead className="border-b border-slate-100"><tr>{cols.map(([k, l], i) => <th key={k} className={clsx(th, i === 0 && 'pl-5')}>{l}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{q.data!.items.map((r) => (
            <tr key={String(r.id)} className="transition-colors hover:bg-slate-50/70">
              {cols.map(([k], i) => <td key={k} className={clsx('px-3 py-2.5 text-slate-600', i === 0 && 'pl-5 text-slate-800', k === 'query' && 'max-w-md truncate', ['rank_ms', 'created_at', 'n_results', 'n_history', 'n_candidates'].includes(k) && 'tnum')}>{cell(k, r[k])}</td>)}
            </tr>))}</tbody>
        </table></div>
      )}
      {q.data && <div className="pb-5"><Pagination page={page} pages={q.data.pages} onChange={setPage} /></div>}
    </Card>
  )
}
