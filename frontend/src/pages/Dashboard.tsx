import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowRight, Bookmark, Compass, PlayCircle, Sparkles, Trophy, UserRound } from 'lucide-react'
import { api } from '@/api/endpoints'
import { useAuth } from '@/hooks/useAuth'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, ProgressBar, SectionHeader, Skeleton, TextLink, UnderlineTabs, fmt } from '@/components/ui'
import { CourseCard } from '@/components/CourseCard'
import { MatchPill, domainTheme } from '@/components/visual'
import type { Dashboard as DashboardData } from '@/types'

export default function Dashboard() {
  const { user } = useAuth()
  const q = useQuery({ queryKey: ['dashboard'], queryFn: api.dashboard })
  if (q.isLoading) return (
    <div className="space-y-6">
      <Skeleton className="h-7 w-64" />
      <Skeleton className="h-[104px]" />
      <div className="grid gap-6 xl:grid-cols-3"><Skeleton className="h-96 xl:col-span-2" /><Skeleton className="h-96" /></div>
    </div>
  )
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data!
  const p = d.profile
  const firstName = fmt.givenName(user?.full_name)

  const STATS: { label: string; value: ReactNode; icon: ReactNode; tone: string }[] = [
    { label: 'Eligible', value: fmt.num(d.stats.suitable_courses), icon: <Compass />, tone: 'bg-brand-50 text-brand-600' },
    { label: 'Completed', value: d.stats.completed, icon: <Trophy />, tone: 'bg-emerald-50 text-emerald-600' },
    { label: 'In Progress', value: d.stats.in_progress, icon: <PlayCircle />, tone: 'bg-amber-50 text-amber-600' },
    { label: 'Saved', value: d.stats.saved, icon: <Bookmark />, tone: 'bg-violet-50 text-violet-600' },
  ]

  return (
    <div className="space-y-8">
      <PageHeader title={`Welcome back, ${firstName || 'there'} 👋`}
        action={<Link to="/recommendations"><Button><Sparkles className="h-4 w-4" />View all picks</Button></Link>}>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-card">
              <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg [&>svg]:h-[18px] [&>svg]:w-[18px] ${s.tone}`}>{s.icon}</span>
              <div className="min-w-0"><p className="text-lg font-bold leading-tight tnum text-ink">{s.value}</p><p className="truncate text-xs text-slate-500">{s.label}</p></div>
            </div>
          ))}
        </div>
      </PageHeader>

      {(p.completeness < 60 || !p.has_vector) && (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-xl border border-amber-200 bg-gradient-to-r from-amber-50 to-orange-50 px-5 py-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-amber-400 text-white"><UserRound className="h-5 w-5" /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-ink">Complete your profile · {p.completeness}%</p>
            <ProgressBar value={p.completeness} tone="amber" className="mt-2 max-w-xs" />
          </div>
          <Link to="/profile"><Button size="sm">Update profile<ArrowRight className="h-3.5 w-3.5" /></Button></Link>
        </div>
      )}

      <section>
        <SectionHeader title="Top picks for you"
          info={d.cold_start ? 'Cold start: chưa có lịch sử học – gợi ý dựa trên User Profile và MostPop.' : 'Hybrid: Content-Based Filtering + Collaborative Filtering.'}
          action={<TextLink to="/recommendations">View all<ArrowRight className="h-3.5 w-3.5" /></TextLink>} />
        {d.recommendations.length === 0 ? <Card><EmptyState title="No recommendations yet" description="Add profile details or learning history." /></Card> : (
          <div className="grid gap-5 sm:grid-cols-2 md:grid-cols-3">
            {d.recommendations.map((it) => <CourseCard key={it.course.id} course={it.course} top={<MatchPill value={it.match_percentile} />} compact />)}
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="User Profile" action={<TextLink to="/profile">Edit</TextLink>} />
          <div className="space-y-5 p-5">
            <div>
              <div className="mb-1.5 flex justify-between text-xs text-slate-500"><span>Completeness</span><span className="tnum">{p.completeness}%</span></div>
              <ProgressBar value={p.completeness} />
            </div>
            <Info label="Field of Study" value={p.field_of_study} />
            <Info label="Career Goal" value={p.career_goal} />
            <div>
              <p className="mb-1.5 text-xs text-slate-400">Interests</p>
              {p.interests.length ? <div className="flex flex-wrap gap-1.5">{p.interests.map((x) => <Badge key={x} color="brand">{x}</Badge>)}</div> : <p className="text-sm text-slate-400">Not set</p>}
            </div>
            <Info label="Knowledge & Skills" value={d.n_skills_acquired ? `${d.n_skills_acquired} skills · ${d.stats.history} courses` : null} />
          </div>
        </Card>
        <Footprint d={d} />
        <ActivityCard d={d} />
      </div>
    </div>
  )
}

function Footprint({ d }: { d: DashboardData }) {
  const [tab, setTab] = useState<'domains' | 'skills'>('domains')
  return (
    <Card>
      <div className="flex items-center justify-between border-b border-slate-100 px-5">
        <UnderlineTabs value={tab} onChange={setTab} items={[{ value: 'domains', label: 'Domains' }, { value: 'skills', label: 'Skills Acquired', count: d.skills_acquired.length }]} />
      </div>
      {tab === 'domains' ? (
        d.history_domains.length === 0 ? <EmptyState title="No learning history" description="Mark courses as In Progress or Completed." /> : (
          <div className="h-64 px-3 py-4">
            <ResponsiveContainer>
              <BarChart data={d.history_domains} layout="vertical" margin={{ left: 8, right: 16 }}>
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 12, fill: '#475569' }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: '#f8fafc' }} formatter={(v: number) => [v, 'Courses']}
                  contentStyle={{ borderRadius: 8, border: '1px solid #e2e8f0', fontSize: 12, boxShadow: '0 4px 12px -2px rgba(15,23,42,.08)' }} />
                <Bar isAnimationActive={false} dataKey="count" radius={[0, 6, 6, 0]} barSize={14}>
                  {d.history_domains.map((x) => <Cell key={x.name} fill={domainTheme(x.name).to} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )
      ) : (
        <div className="flex max-h-64 flex-wrap content-start gap-1.5 overflow-y-auto p-5">
          {d.skills_acquired.length === 0 && <EmptyState className="w-full" title="No skills yet" />}
          {d.skills_acquired.map((s, i) => <Badge key={s.name} color={(["brand", "green", "violet", "cyan", "amber", "rose"] as const)[i % 6]}>{s.name}{s.count > 1 && <span className="tnum opacity-60">×{s.count}</span>}</Badge>)}
        </div>
      )}
    </Card>
  )
}

function ActivityCard({ d }: { d: DashboardData }) {
  const [tab, setTab] = useState<'progress' | 'searches' | 'activity'>('progress')
  const row = 'block px-5 py-3 transition-colors hover:bg-slate-50/80'
  return (
    <Card>
      <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-5">
        <UnderlineTabs value={tab} onChange={setTab} items={[
          { value: 'progress', label: 'In Progress', count: d.in_progress.length },
          { value: 'searches', label: 'Searches' },
          { value: 'activity', label: 'Activity' },
        ]} />
        <TextLink to={tab === 'activity' ? '/history?tab=activity' : '/history'} className="hidden sm:inline-flex">History</TextLink>
      </div>
      <ul className="max-h-64 divide-y divide-slate-100 overflow-y-auto">
        {tab === 'progress' && (d.in_progress.length === 0 ? <li><EmptyState title="Nothing in progress" /></li> :
          d.in_progress.map((m) => (
            <li key={m.course.id}><Link to={`/courses/${m.course.id}`} className={row}>
              <p className="truncate text-sm font-medium text-slate-800">{m.course.title}</p>
              <p className="mt-0.5 text-xs text-slate-400">Started {fmt.date(m.date)}</p>
            </Link></li>
          )))}
        {tab === 'searches' && (d.recent_searches.length === 0 ? <li><EmptyState title="No searches yet" /></li> :
          d.recent_searches.map((s) => (
            <li key={s.id}><Link to={`/search?q=${encodeURIComponent(s.query)}`} className={row}>
              <p className="truncate text-sm text-slate-800">{s.query}</p>
              <p className="mt-0.5 text-xs tnum text-slate-400">{fmt.datetime(s.created_at)} · {s.n_results} results</p>
            </Link></li>
          )))}
        {tab === 'activity' && (d.recent_activity.length === 0 ? <li><EmptyState title="No activity yet" /></li> :
          d.recent_activity.map((a) => (
            <li key={a.id} className="px-5 py-3">
              <p className="truncate text-sm text-slate-800"><span className="font-medium">{a.label}</span>{a.course_title && <span className="text-slate-500"> · {a.course_title}</span>}</p>
              <p className="mt-0.5 text-xs tnum text-slate-400">{fmt.datetime(a.created_at)}</p>
            </li>
          )))}
      </ul>
    </Card>
  )
}

function Info({ label, value }: { label: string; value: string | null }) {
  return <div><p className="text-xs text-slate-400">{label}</p><p className="mt-0.5 text-sm text-slate-800">{value || <span className="text-slate-400">Not set</span>}</p></div>
}
