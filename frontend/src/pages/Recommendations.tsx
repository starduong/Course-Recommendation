import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, ArrowRight, Check, RefreshCw, Sparkles, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { RecommendationCard } from '@/components/Recommendation'
import { useLlmExplanations } from '@/hooks/useLlmExplanations'
import { Button, EmptyState, ErrorState, InfoTip, PageHeader, Skeleton, Tabs, TextLink, clsx } from '@/components/ui'

export default function Recommendations() {
  const [k, setK] = useState<'5' | '10' | '20'>('10')
  const q = useQuery({ queryKey: ['recs', k], queryFn: () => api.recommendations(Number(k)) })
  const d = q.data
  const llm = useLlmExplanations(d)

  return (
    <div>
      <PageHeader title="Recommended for you" icon={<Sparkles />}
        action={<>
          <Tabs value={k} onChange={setK} items={[{ value: '5', label: 'Top 5' }, { value: '10', label: 'Top 10' }, { value: '20', label: 'Top 20' }]} />
          <Button variant="outline" size="icon" className="h-8 w-8" onClick={() => q.refetch()} disabled={q.isFetching} title="Refresh" aria-label="Refresh">
            <RefreshCw className={clsx('h-4 w-4', q.isFetching && 'animate-spin')} />
          </Button>
        </>} />

      {d && (
        <div className="mb-5 flex flex-wrap items-center gap-2 text-[13px]">
          <Flag ok={d.has_profile_vector} label="Profile vector" />
          <Flag ok={d.n_history > 0} label={`History · ${d.n_history}`} />
          <Flag ok={d.ncf_available} label="NCF" tip="Learner có trong dữ liệu huấn luyện NCF." />
                    <span className="rounded-full bg-violet-50 px-3 py-1 font-semibold tnum text-violet-700">{d.n_candidates} candidates</span>
          <span className="rounded-full bg-amber-50 px-3 py-1 font-semibold tnum text-amber-700" title="Filtered by prerequisite">{d.n_filtered_prereq} filtered</span>
          <span className="rounded-full bg-sky-50 px-3 py-1 font-semibold tnum text-sky-700">{d.timings.total_ms.toFixed(0)} ms</span>
          {d.llm_explanations?.enabled && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 font-semibold text-brand-700" title={`Giải thích được ${d.llm_explanations.model} diễn đạt lại từ số liệu của engine`}>
              <Sparkles className="h-3.5 w-3.5" />AI explanations
            </span>
          )}
          <TextLink to="/insights" className="ml-auto">Pipeline details<ArrowRight className="h-3.5 w-3.5" /></TextLink>
        </div>
      )}

      {d && (d.cold_start || !d.has_profile_vector) && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200/70 bg-amber-50/60 px-4 py-3 text-[13px] text-amber-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
          <span className="flex-1">
            {d.cold_start ? (d.has_profile_vector ? 'Cold start — ranking uses User Profile (BGE) and MostPop only.' : 'Cold start — ranking uses MostPop only.') : 'No profile vector yet.'}
          </span>
          <Link to="/profile" className="font-medium text-amber-900 underline-offset-2 hover:underline">Update profile</Link>
        </div>
      )}

      {q.isLoading ? <div className="space-y-3">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
          : d!.items.length === 0 ? <EmptyState title="No eligible courses left" description="All remaining courses require a prerequisite you haven’t taken yet."
            action={<Link to="/courses"><Button variant="outline" size="sm">Browse courses</Button></Link>} />
            : <div className={clsx('space-y-3 transition-opacity', q.isFetching && 'opacity-60')}>{d!.items.map((it) => <RecommendationCard key={it.course.id} item={it} llm={llm[it.rank]} />)}</div>}

      {d && (
        <p className="mt-8 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs tnum text-slate-400">
          <span>{d.experiment.name}</span>
          <span>nDCG@10 val {d.experiment.val_ndcg10}</span>
          <span>test {d.experiment.test_ndcg10}</span>
          <span>HR@10 {d.experiment.test_hr10}</span>
          <InfoTip side="top">“Match” là percentile xếp hạng của khóa trong các khóa ứng viên (không phải xác suất).</InfoTip>
        </p>
      )}
    </div>
  )
}

function Flag({ ok, label, tip }: { ok: boolean; label: string; tip?: string }) {
  return (
    <span className={clsx('inline-flex items-center gap-1.5 rounded-full px-3 py-1 font-semibold', ok ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-400')} title={tip}>
      {ok ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <X className="h-3.5 w-3.5" />}{label}
    </span>
  )
}
