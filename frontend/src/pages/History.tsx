import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, CircleSlash, History as HistoryIcon, Star, Trash2 } from 'lucide-react'
import { api } from '@/api/endpoints'
import { useCourseActions } from '@/hooks/useCourseActions'
import { Button, Card, EmptyState, ErrorState, LevelBadge, ListSkeleton, Menu, PageHeader, StatusDot, clsx, fmt } from '@/components/ui'
import { STATUS_LABEL, STATUS_TONE } from './Profile'


export default function History() {
  return (
    <div>
      <PageHeader icon={<HistoryIcon />} title="Learning History" />
      <CoursesTab />
    </div>
  )
}

function CoursesTab() {
  const q = useQuery({ queryKey: ['myCourses'], queryFn: () => api.myCourses() })
  const { update, remove } = useCourseActions()
  return (
    <Card className="overflow-hidden">
      <div className="flex h-[52px] items-center justify-between gap-4 border-b border-slate-100 px-5">
        <h3 className="text-[15px] font-bold text-ink">Completed courses</h3>
        <span className="shrink-0 text-xs tnum text-slate-400">{q.data?.length ?? 0} courses</span>
      </div>
      {q.isLoading ? <ListSkeleton /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.data!.length === 0 ? (
        <EmptyState icon={<HistoryIcon />} title="No courses" description="Open a course and click Start learning or Completed to add it here."
          action={<Link to="/courses"><Button variant="outline" size="sm">Browse courses</Button></Link>} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b border-slate-100 text-left text-xs text-slate-400">
              <tr>
                <th className="px-5 py-2.5 font-medium">Course</th>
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
                    <div className="mt-1 flex items-center gap-3"><LevelBadge level={m.course.level} /><span className="truncate text-xs text-slate-400">{m.course.partner}</span>{m.status !== 'completed' && <StatusDot tone={STATUS_TONE[m.status]}>{STATUS_LABEL[m.status]}</StatusDot>}</div>
                  </td>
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
