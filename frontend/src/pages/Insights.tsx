import { BrainCircuit, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/endpoints'
import { COMP_COLOR, COMP_SHORT, CompDot } from '@/components/Recommendation'
import { Badge, Card, CardHeader, EmptyState, ErrorState, InfoTip, KV, MeterBar, PageHeader, Skeleton, StatusDot, clsx, fmt, selectCls } from '@/components/ui'
import { VectorStrip } from './Profile'
import { useLlmExplanations } from '@/hooks/useLlmExplanations'
import type { ComponentKey, CourseRef, Insights, RecResponse } from '@/types'

const TIMING_LABEL: Record<string, string> = { scoring_ms: 'Scoring', ensemble_ms: 'z-score + ensemble', rerank_ms: 'Re-ranking', explain_ms: 'Explanation', total_ms: 'Total' }
const th = 'px-3 py-2.5 text-xs font-medium text-slate-400'

export default function Insights() {
  const [preset, setPreset] = useState('lai_tat_ca')
  const [k, setK] = useState(10)
  const presets = useQuery({ queryKey: ['presets'], queryFn: api.presets, staleTime: Infinity })
  const q = useQuery({ queryKey: ['insights', preset, k], queryFn: () => api.insights(k, preset), placeholderData: keepPreviousData })
  const cur = presets.data?.find((p) => p.key === preset)

  return (
    <div>
      <PageHeader icon={<BrainCircuit />} title={<span className="inline-flex items-center gap-2">Pipeline Insights
        <InfoTip>Mọi con số được engine tính trực tiếp cho tài khoản đang đăng nhập: User Profile embedding, semantic retrieval, điểm từng model, z-score, ensemble, re-ranking và Top-K.</InfoTip></span>}
        action={<>
          <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={preset} onChange={(e) => setPreset(e.target.value)} aria-label="Preset">
            {presets.data?.map((p) => <option key={p.key} value={p.key}>{p.label}{p.val_ndcg10 != null ? ` · val ${p.val_ndcg10}` : p.test_ndcg10 ? ` · test ${p.test_ndcg10}` : ''}</option>)}
          </select>
          <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={k} onChange={(e) => setK(Number(e.target.value))} aria-label="Top-K">{[5, 10, 20].map((n) => <option key={n} value={n}>Top-{n}</option>)}</select>
        </>} />
      {cur && (
        <div className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px]">
          <span className="flex items-center gap-1.5 text-slate-500">Weights<InfoTip>Các cấu hình hybrid lấy từ notebook (chọn trên val) – dùng để so sánh / ablation.</InfoTip></span>
          {Object.entries(cur.weights).map(([c, w]) => (
            <span key={c} className="inline-flex items-center gap-1.5 text-slate-700"><CompDot c={c as ComponentKey} />{COMP_SHORT[c as ComponentKey]}<b className="font-mono font-medium tnum">{w}</b></span>
          ))}
        </div>
      )}
      {q.isLoading ? <div className="space-y-4"><Skeleton className="h-20" /><Skeleton className="h-72" /></div>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : <Pipeline d={q.data!} fetching={q.isFetching} />}
    </div>
  )
}

function Step({ n, title, info, children }: { n: number; title: string; info?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="relative pl-11">
      <div className="absolute left-0 top-0 flex h-7 w-7 items-center justify-center rounded-full bg-white font-mono text-xs font-medium tnum text-slate-700 ring-1 ring-slate-200">{n}</div>
      <div className="absolute bottom-[-40px] left-[13.5px] top-9 w-px bg-slate-200" />
      <div className="mb-4 flex min-h-7 items-center gap-2"><h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>{info && <InfoTip>{info}</InfoTip>}</div>
      {children}
    </section>
  )
}

function Pipeline({ d, fetching }: { d: RecResponse; fetching: boolean }) {
  const ins = d.insights!
  const lr = ins.learner_representation
  const comps = Object.keys(d.weights) as ComponentKey[]
  const chart = d.items.map((it) => ({ name: it.course.title.length > 28 ? it.course.title.slice(0, 27) + '…' : it.course.title,
    ...Object.fromEntries(comps.map((c) => [c, +it.components[c].contribution.toFixed(3)])) }))

  return (
    <div className={clsx('space-y-10 transition-opacity', fetching && 'opacity-60')}>
      <Card className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 py-4 sm:grid-cols-5">
        {Object.entries(d.timings).map(([kk, v]) => (
          <KV key={kk} k={TIMING_LABEL[kk] ?? kk} v={<span className={clsx(kk === 'total_ms' && 'text-brand-700')}>{v.toFixed(1)} ms</span>} mono />
        ))}
      </Card>

      <Step n={1} title="Learner Representation" info="User Profile text (Field of Study + Interests + Career Goal) → vector BGE-M3; lịch sử học → recency weight w = 0.5^(số khóa lùi về trước).">
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-5">
            {lr.vector_dim ? (<div className="space-y-5">
              <div><p className="mb-1.5 text-xs text-slate-400">User Profile text</p><p className="rounded-lg bg-slate-50 px-3 py-2.5 font-mono text-xs leading-relaxed text-slate-600">{lr.profile_text}</p></div>
              <div className="grid grid-cols-3 gap-3"><KV k="Model" v={lr.model} mono /><KV k="Dimensions" v={lr.vector_dim} mono /><KV k="‖v‖₂" v={lr.vector_norm.toFixed(4)} mono /></div>
              <VectorStrip values={lr.vector_preview} />
            </div>) : <EmptyState title="No User Profile vector" action={<Link to="/profile" className="text-[13px] font-medium text-slate-700 underline">Update User Profile</Link>} />}
          </Card>
          <Card>
            <CardHeader title="Learning History" meta={lr.history.length} info="Sắp theo thời gian; recency weight dùng cho BM25, BGE và Markov Order-1." />
            <div className="max-h-80 overflow-y-auto">
              {lr.history.length === 0 ? <EmptyState title="Cold start" description="No learning history yet." /> : (
                <table className="w-full text-[13px]"><tbody className="divide-y divide-slate-100">
                  {[...lr.history].reverse().map((h) => (
                    <tr key={h.id}>
                      <td className="max-w-0 truncate px-5 py-2"><Link to={`/courses/${h.id}`} className="text-slate-700 hover:text-brand-700">{h.title}</Link></td>
                      <td className="whitespace-nowrap px-2 py-2 text-xs tnum text-slate-400">{h.date}</td>
                      <td className="w-36 px-5 py-2"><div className="flex items-center gap-2"><MeterBar value={h.recency_weight} max={1} className="flex-1" color="bg-brand-500" /><span className="w-10 text-right font-mono text-xs tnum text-slate-500">{h.recency_weight.toFixed(3)}</span></div></td>
                    </tr>
                  ))}
                </tbody></table>
              )}
            </div>
          </Card>
        </div>
      </Step>

      <Step n={2} title="Semantic Retrieval" info={ins.retrieval.note}>
        <div className="grid gap-4 lg:grid-cols-2">
          <RefList title="User Profile (BGE)" info="cosine(profile, course)" rows={ins.retrieval.by_profile} empty="No User Profile vector" />
          <RefList title="BGE · learning history" info="Σ wⱼ · cosine(learned course j, course)" rows={ins.retrieval.by_history_semantic} empty="No learning history" />
        </div>
      </Step>

      <Step n={3} title="Component Scoring" info="Raw score của từng model trên các khóa chưa học. CBF = Content-Based Filtering, CF = Collaborative Filtering, Baseline = phương pháp đối chứng. Model không có tín hiệu (hằng số) cho z = 0.">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(Object.entries(ins.components) as [ComponentKey, Insights['components'][ComponentKey]][]).map(([c, s]) => (
            <Card key={c} className={clsx('flex flex-col p-5', !s.active && 'opacity-60')}>
              <div className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2 text-sm font-semibold text-slate-900"><CompDot c={c} /><span className="truncate">{s.label}</span></span>
                <GroupBadge group={s.group} />
              </div>
              <div className="mt-4 grid grid-cols-4 gap-2">
                {([['w', s.weight, 2], ['μ', s.mean, 3], ['σ', s.std, 3], ['max', s.max, 3]] as [string, number, number][]).map(([l, v, dd]) => <KV key={l} k={l} v={v.toFixed(dd)} mono />)}
              </div>
              {!s.active ? <p className="mt-4 text-xs text-slate-500">No signal for this learner (z = 0).</p> : (
                <ol className="mt-4 space-y-1.5 border-t border-slate-100 pt-3 text-xs">{s.top.map((t, i) => (
                  <li key={t.id} className="flex justify-between gap-3"><span className="truncate text-slate-600"><span className="mr-1.5 tnum text-slate-300">{i + 1}</span>{t.title}</span><span className="font-mono tnum text-slate-400">{t.value.toFixed(3)}</span></li>
                ))}</ol>
              )}
            </Card>
          ))}
        </div>
      </Step>

      <Step n={4} title="Ensemble · z-score & weighted sum" info="zᵢ = (sᵢ − μ) / σ tính theo từng người trên khóa chưa học; hybrid score = Σ wᵢ · zᵢ. Bảng là 20 khóa có hybrid score cao nhất trước re-ranking.">
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-[13px]">
            <thead className="border-b border-slate-100">
              <tr><th className={clsx(th, 'pl-5 text-left')}>#</th><th className={clsx(th, 'text-left')}>Course</th>
                {comps.map((c) => <th key={c} className={clsx(th, 'text-right')} title={`z (${COMP_SHORT[c]})`}><span className="inline-flex items-center gap-1.5"><CompDot c={c} />{COMP_SHORT[c]}</span></th>)}
                <th className={clsx(th, 'text-right')}>Hybrid</th><th className={clsx(th, 'pr-5 text-left')}>Result</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ins.ranking.map((r, i) => (
                <tr key={r.id} className={clsx(r.status === 'filtered' && 'text-slate-400')}>
                  <td className="py-2 pl-5 pr-3 font-mono text-xs tnum text-slate-400">{i + 1}</td>
                  <td className="max-w-[260px] truncate px-3 py-2"><Link to={`/courses/${r.id}`} className={clsx('hover:text-brand-700', r.status === 'filtered' ? 'text-slate-400 line-through decoration-slate-300' : 'text-slate-700')}>{r.title}</Link></td>
                  {comps.map((c) => <td key={c} className="px-3 py-2 text-right"><ZCell z={r.z[c]} /></td>)}
                  <td className="px-3 py-2 text-right font-mono font-medium tnum text-slate-900">{r.score.toFixed(3)}</td>
                  <td className="py-2 pl-3 pr-5">{r.status === 'selected' ? <StatusDot tone="green">Top-K</StatusDot> : r.status === 'filtered' ? <span title={r.filter_reason ?? ''}><StatusDot tone="rose">Filtered</StatusDot></span> : <StatusDot tone="slate">Below Top-K</StatusDot>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </Step>

      <Step n={5} title="Re-ranking" info={`Loại ${d.n_history} khóa đã học, khóa chưa học khóa liền trước trong chuỗi (spec_prev), khóa trùng lặp và khóa bị ẩn.`}>
        <Card>
          {ins.filtered.length === 0 ? <EmptyState title="Nothing filtered at this step" /> : (
            <ul className="divide-y divide-slate-100">
              {ins.filtered.map((f) => (
                <li key={f.id} className="flex gap-3 px-5 py-2.5 text-[13px]">
                  <span className="w-14 shrink-0 pt-px font-mono text-xs tnum text-slate-400">rank {f.position}</span>
                  <div className="min-w-0">
                    <Link to={`/courses/${f.id}`} className="block truncate text-slate-700 hover:text-brand-700">{f.title}</Link>
                    <p className="mt-0.5 text-xs text-slate-500"><span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-rose-500 align-middle" />{f.reason}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </Step>

      <Step n={6} title={`Top-${d.items.length} · contribution per model`} info="Mỗi cột là wᵢ · zᵢ – phần đóng góp thật của từng mô hình vào điểm cuối. Đây cũng là cơ sở của phần giải thích cho người dùng.">
        <Card className="p-5">
          {d.items.length === 0 ? <EmptyState title="No courses" /> : (
            <div style={{ height: Math.max(280, d.items.length * 34 + 40) }}>
              <ResponsiveContainer>
                <BarChart data={chart} layout="vertical" stackOffset="sign" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid horizontal={false} stroke="#f1f5f9" />
                  <XAxis type="number" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="name" width={210} tick={{ fontSize: 12, fill: '#475569' }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: '#f8fafc' }} formatter={(v: number, n: string) => [v.toFixed(3), COMP_SHORT[n as ComponentKey] ?? n]}
                    contentStyle={{ borderRadius: 8, border: '1px solid #e2e8f0', fontSize: 12, boxShadow: '0 4px 12px -2px rgba(15,23,42,.08)' }} />
                  <Legend formatter={(v) => <span style={{ color: '#475569' }}>{COMP_SHORT[v as ComponentKey] ?? v}</span>} iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
                  <ReferenceLine x={0} stroke="#cbd5e1" />
                  {comps.map((c) => <Bar isAnimationActive={false} key={c} dataKey={c} stackId="a" fill={COMP_COLOR[c]} stroke="#fff" strokeWidth={1} barSize={16} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </Step>

      <Step n={7} title="Explanation layer · template vs LLM" info="Câu mẫu: engine chèn số liệu vào mẫu cố định. LLM: Gemini chỉ diễn đạt lại cùng dữ kiện đó (facts ẩn danh); output bị loại và thay bằng câu mẫu nếu có số / tên khóa không có trong dữ kiện, thuật ngữ kỹ thuật hoặc câu cụt. Không ảnh hưởng điểm số hay thứ hạng.">
        <ExplanationCompare d={d} />
      </Step>

      <section className="pl-11">
        <Card>
          <CardHeader title="Experimental results · default hybrid" info="Baseline_Final.ipynb. Đo trên 14.237 người học (test), khóa cuối của mỗi người là đáp án, xếp hạng cả 178 khóa, bỏ khóa đã học." />
          <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-4">
            {([['nDCG@10 · val', d.experiment.val_ndcg10], ['nDCG@10 · test', d.experiment.test_ndcg10], ['HR@10 · test', d.experiment.test_hr10], ['MRR · test', d.experiment.test_mrr]] as [string, number][]).map(([l, v]) => (
              <div key={l} className="bg-white px-5 py-4"><p className="text-xs text-slate-400">{l}</p><p className="mt-1 font-mono text-xl font-semibold tnum text-slate-900">{fmt.dec(v, 4)}</p></div>
            ))}
          </div>
        </Card>
      </section>

      <BenchmarkTable />
    </div>
  )
}

const SOURCE_TONE = { llm: 'green', cache: 'brand', template: 'slate', pending: 'amber' } as const

function ExplanationCompare({ d }: { d: RecResponse }) {
  const llm = useLlmExplanations(d)
  const st = useQuery({ queryKey: ['llm-status', d.run_id], queryFn: api.explanationsStatus, enabled: !!d.llm_explanations, staleTime: 5_000,
    refetchInterval: Object.values(llm).some((x) => x.state === 'loading') ? 3_000 : false })
  const s = st.data
  if (!d.llm_explanations?.enabled) {
    return <Card><EmptyState title="LLM explanations are off" description="Đặt GEMINI_API_KEY và LLM_EXPLAIN_ENABLED=true trong backend/.env để bật." /></Card>
  }
  return (
    <div className="space-y-4">
      {s && (
        <Card className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 py-4 sm:grid-cols-6">
          <KV k="Model" v={<span className="text-[13px]">{s.model}</span>} />
          <KV k="Fallback" v={<span className="text-[13px]">{s.fallback_model ?? '—'}</span>} />
          <KV k="Faithfulness" v={s.faithfulness_rate == null ? '—' : `${(s.faithfulness_rate * 100).toFixed(1)}%`} mono />
          <KV k="LLM latency p50 / p95" v={s.latency_ms.p50 == null ? '—' : `${(s.latency_ms.p50 / 1000).toFixed(1)} / ${((s.latency_ms.p95 ?? 0) / 1000).toFixed(1)} s`} mono />
          <KV k="Cache hits" v={s.stats.cache_hit ?? 0} mono />
          <KV k="Batch · RPM limit" v={`${s.batch_size} · ${s.rpm_limit_per_model}`} mono />
        </Card>
      )}
      <Card className="divide-y divide-slate-100">
        {d.items.map((it) => {
          const x = llm[it.rank]
          const data = x && x.state !== 'loading' ? x.data : undefined
          return (
            <div key={it.rank} className="grid gap-4 px-5 py-4 lg:grid-cols-2">
              <div>
                <p className="mb-1.5 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 font-mono text-slate-400">#{it.rank}</span>{it.course.title}</p>
                <p className="mb-1 text-xs font-medium text-slate-400">Template</p>
                <ul className="space-y-1 text-[13px] text-slate-600">
                  {it.reasons.map((r, i) => <li key={i} className="flex items-start gap-2.5"><CompDot c={r.component} className="mt-[7px]" />{r.text}</li>)}
                </ul>
              </div>
              <div>
                <p className="mb-1 flex items-center gap-2 text-xs font-medium text-slate-400">
                  <Sparkles className="h-3.5 w-3.5 text-brand-500" />LLM
                  {x?.state === 'loading' ? <StatusDot tone="amber">generating…</StatusDot>
                    : data ? <span title={data.reason ?? ''}><StatusDot tone={SOURCE_TONE[data.source]}>{data.source}{data.reason ? ` · ${data.reason}` : ''}</StatusDot></span> : null}
                </p>
                {x?.state === 'ready' ? (
                  <>
                    <p className="text-[13px] font-medium text-slate-800">{x.data.summary}</p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-slate-600">{x.data.bullets.map((b, i) => <li key={i}>{b}</li>)}</ul>
                  </>
                ) : x?.state === 'loading' ? <Skeleton className="h-16" /> : <p className="text-[13px] text-slate-400">Dùng câu mẫu (fallback).</p>}
              </div>
            </div>
          )
        })}
      </Card>
    </div>
  )
}

function ZCell({ z }: { z: number }) {
  const a = Math.min(1, Math.abs(z) / 3)
  return <span className="inline-block min-w-[52px] rounded px-1.5 py-0.5 text-right font-mono text-xs tnum text-slate-700" style={{ background: z >= 0 ? `rgba(35,71,235,${a * 0.22})` : `rgba(225,29,72,${a * 0.16})` }}>{z.toFixed(2)}</span>
}

function RefList({ title, info, rows, empty }: { title: string; info: string; rows: CourseRef[]; empty: string }) {
  const max = Math.max(1e-6, ...rows.map((r) => r.value))
  return (
    <Card>
      <CardHeader title={title} info={info} />
      {rows.length === 0 ? <EmptyState title={empty} /> : (
        <ol className="space-y-2.5 p-5">
          {rows.map((r, i) => (
            <li key={r.id} className="grid grid-cols-[16px_1fr_112px] items-center gap-3 text-[13px]">
              <span className="font-mono text-xs tnum text-slate-300">{i + 1}</span>
              <Link to={`/courses/${r.id}`} className="truncate text-slate-700 hover:text-brand-700">{r.title}</Link>
              <div className="flex items-center gap-2"><MeterBar value={r.value} max={max} className="flex-1" color="bg-slate-700" /><span className="w-10 text-right font-mono text-xs tnum text-slate-500">{r.value.toFixed(3)}</span></div>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}

const GROUP_COLOR: Record<string, 'amber' | 'brand' | 'slate' | 'green'> = { CF: 'amber', CBF: 'brand', Baseline: 'slate', Hybrid: 'green' }
const GROUP_TITLE: Record<string, string> = { CF: 'Collaborative Filtering', CBF: 'Content-Based Filtering', Baseline: 'Baseline (phương pháp đối chứng)', Hybrid: 'Hybrid ensemble' }

export function GroupBadge({ group }: { group: string }) {
  return <span title={GROUP_TITLE[group] ?? group}><Badge color={GROUP_COLOR[group] ?? 'slate'}>{group}</Badge></span>
}

const METRICS = ['HR@5', 'HR@10', 'HR@20', 'nDCG@10', 'MRR'] as const

/** Bảng benchmark: kết quả test của từng phương pháp trong notebook (ô 17) – tên chuẩn tiếng Anh. */
function BenchmarkTable() {
  const q = useQuery({ queryKey: ['benchmark'], queryFn: api.benchmark, staleTime: Infinity })
  if (q.isLoading) return <section className="pl-11"><Skeleton className="h-72" /></section>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const b = q.data!
  const rows = [b.hybrid, ...b.methods]
  const best = Math.max(...b.methods.map((m) => m['nDCG@10']))
  return (
    <section className="pl-11">
      <Card className="overflow-hidden">
        <CardHeader title="Benchmark · single methods vs. hybrid" meta="test set" info={`${b.source}. CF = Collaborative Filtering · CBF = Content-Based Filtering · Baseline = phương pháp đối chứng.`} />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-[13px]">
            <thead className="border-b border-slate-100">
              <tr><th className={clsx(th, 'pl-5 text-left')}>Method</th><th className={clsx(th, 'text-left')}>Group</th>
                {METRICS.map((m) => <th key={m} className={clsx(th, 'text-right')}>{m}</th>)}
                <th className={clsx(th, 'pr-5 text-left')}>In hybrid</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.name} className={clsx(r.group === 'Hybrid' && 'bg-slate-50/80 font-medium')}>
                  <td className="py-2.5 pl-5 pr-3 text-slate-800"><span className="inline-flex items-center gap-2">{r.component ? <CompDot c={r.component} /> : <span className="w-2" />}{r.name}</span></td>
                  <td className="px-3 py-2.5"><GroupBadge group={r.group} /></td>
                  {METRICS.map((m) => (
                    <td key={m} className={clsx('px-3 py-2.5 text-right font-mono tnum', m === 'nDCG@10' && r[m] === best ? 'font-semibold text-brand-700' : 'text-slate-600')}>{r[m].toFixed(4)}</td>
                  ))}
                  <td className="py-2.5 pl-3 pr-5 text-xs text-slate-500">{r.group === 'Hybrid' ? 'Default config' : r.component ? 'Yes' : r.group === 'Baseline' ? 'Reference only' : 'Weight 0 (not served)'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </section>
  )
}
