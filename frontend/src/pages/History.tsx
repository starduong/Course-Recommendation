import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CheckCircle2, CircleSlash, History as HistoryIcon, Star, Trash2 } from 'lucide-react'
import { api } from '@/api/endpoints'
import { useCourseActions } from '@/hooks/useCourseActions'
import { Button, Card, EmptyState, ErrorState, InfoTip, LevelBadge, ListSkeleton, Menu, PageHeader, Pagination, StatusDot, Tabs, UnderlineTabs, clsx, fmt, selectCls } from '@/components/ui'
import { STATUS_LABEL, STATUS_TONE } from './Profile'
import type { InteractionStatus } from '@/types'

const EVENTS = [['', 'All events'], ['view_course', 'View Course'], ['search', 'Search'], ['recommend', 'Recommendation Generated'], ['save', 'Save Course'], ['enroll', 'Start Learning'], ['complete', 'Completed'], ['mark_not_learned', 'Marked as Not Learned'], ['profile_update', 'User Profile Updated'], ['login', 'Login']]

export default function History() {
  const [sp, setSp] = useSearchParams()
  const tab = (sp.get('tab') as 'courses' | 'activity') ?? 'courses'
  return (
    <div>
      <PageHeader icon={<HistoryIcon />} title={<span className="inline-flex items-center gap-2">Learning History
        <InfoTip>Completed / In Progress là lịch sử đầu vào của Recommendation System. Not Learned: bản ghi được giữ lại nhưng xem như chưa học.</InfoTip></span>}
        action={<Tabs value={tab} onChange={(v) => setSp({ tab: v })} items={[{ value: 'courses', label: 'Courses' }, { value: 'activity', label: 'Activity Log' }]} />} />
      {tab === 'courses' ? <CoursesTab /> : <ActivityTab />}
    </div>
  )
}

function CoursesTab() {
  const [status, setStatus] = useState<'' | InteractionStatus>('')
  const q = useQuery({ queryKey: ['myCourses', status], queryFn: () => api.myCourses(status || undefined) })
  const { update, remove } = useCourseActions()
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-5">
        <UnderlineTabs value={status} onChange={setStatus} items={[{ value: '', label: 'All' }, { value: 'completed', label: 'Completed' }, { value: 'in_progress', label: 'In Progress' }, { value: 'not_learned', label: 'Not Learned' }]} />
        <span className="hidden shrink-0 text-xs tnum text-slate-400 sm:block">{q.data?.length ?? 0} courses</span>
      </div>
      {q.isLoading ? <ListSkeleton /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.data!.length === 0 ? (
        <EmptyState icon={<HistoryIcon />} title="No courses" description="Start a course or add Completed Courses in your profile."
          action={<Link to="/profile"><Button variant="outline" size="sm">Add Completed Courses</Button></Link>} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b border-slate-100 text-left text-xs text-slate-400">
              <tr>
                <th className="px-5 py-2.5 font-medium">Course</th>
                <th className="px-3 py-2.5 font-medium">Status</th>
                <th className="px-3 py-2.5 font-medium">Rating</th>
                <th className="px-3 py-2.5 font-medium">Date</th>
                <th className="px-3 py-2.5 font-medium">Source</th>
                <th className="w-12 px-3 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {q.data!.map((m) => (
                <tr key={m.course.id} className={clsx('transition-colors hover:bg-slate-50/70', m.status === 'not_learned' && 'text-slate-400')}>
                  <td className="max-w-[380px] px-5 py-3">
                    <Link to={`/courses/${m.course.id}`} className={clsx('block truncate font-medium hover:text-brand-700', m.status === 'not_learned' ? 'text-slate-500' : 'text-slate-800')}>{m.course.title}</Link>
                    <div className="mt-1 flex items-center gap-3"><LevelBadge level={m.course.level} /><span className="truncate text-xs text-slate-400">{m.course.partner}</span></div>
                  </td>
                  <td className="px-3 py-3"><StatusDot tone={STATUS_TONE[m.status]}>{STATUS_LABEL[m.status]}</StatusDot></td>
                  <td className="px-3 py-3">{m.rating ? <span className="inline-flex items-center gap-1 text-[13px] tnum text-slate-600"><Star className="h-3 w-3 fill-amber-400 text-amber-400" />{m.rating}</span> : <span className="text-slate-300">—</span>}</td>
                  <td className="px-3 py-3 text-[13px] tnum text-slate-500">{fmt.date(m.date)}</td>
                  <td className="px-3 py-3 text-[13px] text-slate-500">{m.source === 'dataset' ? 'Dataset' : 'Web'}</td>
                  <td className="px-3 py-3 text-right">
                    <Menu items={[
                      { label: 'Mark completed', icon: <CheckCircle2 />, hidden: m.status === 'completed', onClick: () => update.mutate({ id: m.course.id, status: 'completed' }) },
                      { label: 'Mark as Not Learned', icon: <CircleSlash />, hidden: m.status === 'not_learned', onClick: () => update.mutate({ id: m.course.id, status: 'not_learned' }) },
                      { label: 'Remove', icon: <Trash2 />, danger: true, hidden: m.source !== 'web', onClick: () => remove.mutate(m.course.id) },
                    ]} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

function ActivityTab() {
  const [page, setPage] = useState(1)
  const [ev, setEv] = useState('')
  const q = useQuery({ queryKey: ['activity', page, ev], queryFn: () => api.activity(page, ev || undefined), placeholderData: keepPreviousData })
  return (
    <Card>
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-5 py-3">
        <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={ev} onChange={(e) => { setEv(e.target.value); setPage(1) }} aria-label="Event type">
          {EVENTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <span className="text-xs tnum text-slate-400">{fmt.num(q.data?.total ?? 0)} events</span>
      </div>
      {q.isLoading ? <ListSkeleton /> : q.isError ? <ErrorState error={q.error} /> : q.data!.items.length === 0 ? <EmptyState title="No activity yet" /> : (
        <ol className="relative mx-5 my-5 border-l border-slate-200">
          {q.data!.items.map((a) => (
            <li key={a.id} className="mb-5 ml-5 last:mb-0">
              <span className="absolute -left-[4.5px] mt-1.5 h-2 w-2 rounded-full bg-slate-300 ring-4 ring-white" />
              <p className="text-sm text-slate-800"><span className="font-medium">{a.label}</span>{a.course_title && <> <span className="text-slate-300">·</span> <Link to={`/courses/${a.course_id}`} className="text-slate-600 hover:text-brand-700">{a.course_title}</Link></>}</p>
              {a.detail && a.event_type !== 'recommend' && <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{a.detail}</p>}
              <p className="mt-0.5 text-xs tnum text-slate-400">{fmt.datetime(a.created_at)}</p>
            </li>
          ))}
        </ol>
      )}
      {q.data && <div className="pb-5"><Pagination page={page} pages={q.data.pages} onChange={setPage} /></div>}
    </Card>
  )
}
