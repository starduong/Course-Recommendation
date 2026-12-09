import { BrainCircuit } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/endpoints'
import { COMP_COLOR, COMP_SHORT, CompDot, EvidenceList, GROUP_LABEL, MODE_LABEL } from '@/components/Recommendation'
import { Badge, Card, CardHeader, EmptyState, ErrorState, InfoTip, KV, MeterBar, PageHeader, Skeleton, StatusDot, clsx, fmt, selectCls } from '@/components/ui'
import type { ComponentKey, CourseRef, Insights, RecMode, RecResponse } from '@/types'

const TIMING_LABEL: Record<string, string> = { scoring_ms: 'Scoring (5 models)', fusion_ms: 'CombSUM + sort', explain_ms: 'Evidence', total_ms: 'Total' }
const th = 'px-3 py-2.5 text-xs font-medium text-slate-400'

export default function Insights() {
  const [preset, setPreset] = useState<RecMode>('hybrid')
  const [k, setK] = useState(10)
  const presets = useQuery({ queryKey: ['presets'], queryFn: api.presets, staleTime: Infinity })
  const q = useQuery({ queryKey: ['insights', preset, k], queryFn: () => api.insights(k, preset), placeholderData: keepPreviousData })
  const cur = presets.data?.find((p) => p.key === preset)

  return (
    <div>
      <PageHeader icon={<BrainCircuit />} title={<span className="inline-flex items-center gap-2">Pipeline Insights
        <InfoTip>Mọi con số được engine tính trực tiếp cho tài khoản đang đăng nhập: User Profile embedding, semantic retrieval, điểm từng model, z-score, ensemble, re-ranking và Top-K.</InfoTip></span>}
        action={<>
          <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={preset} onChange={(e) => setPreset(e.target.value as RecMode)} aria-label="Mode">
            {presets.data?.map((p) => <option key={p.key} value={p.key}>{MODE_LABEL[p.key]} · {p.label}{p.test_ndcg10 != null ? ` · test ${p.test_ndcg10.toFixed(4)}` : ''}</option>)}
          </select>
          <select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={k} onChange={(e) => setK(Number(e.target.value))} aria-label="Top-K">{[5, 10, 20].map((n) => <option key={n} value={n}>Top-{n}</option>)}</select>
        </>} />
      {cur && (
        <div className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px]">
          <span className="flex items-center gap-1.5 text-slate-500">CombSUM · weight 1 each<InfoTip>Lai CombSUM (DaiDien_MoHinh.ipynb, tập coursera): cộng z-score của các thành phần với trọng số bằng nhau rồi chuẩn hóa z lại. Hybrid = 6 thành phần; CF = 4 mô hình CF; Lexical / Semantic = 1 thành phần (36 cặp chunk + hồ sơ, ghép bằng hồi quy logistic).</InfoTip></span>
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
  const all: ComponentKey[] = ['itemknn', 'bpr', 'ncf', 'lexical', 'semantic']
  const chart = d.items.map((it) => ({ name: it.course.title.length > 28 ? it.course.title.slice(0, 27) + '…' : it.course.title,
    ...Object.fromEntries(comps.map((c) => [c, +(it.components[c]?.contribution ?? 0).toFixed(3)])) }))

  return (
    <div className={clsx('space-y-10 transition-opacity', fetching && 'opacity-60')}>
      <Card className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 py-4 sm:grid-cols-5">
        {Object.entries(d.timings).map(([kk, v]) => (
          <KV key={kk} k={TIMING_LABEL[kk] ?? kk} v={<span className={clsx(kk === 'total_ms' && 'text-brand-700')}>{v.toFixed(1)} ms</span>} mono />
        ))}
      </Card>

      <Step n={1} title="Learner Representation" info="Hồ sơ = 3 chunk riêng (ngành, mục tiêu nghề, sở thích), mỗi chunk một vector e5-base-v2; văn bản của mục tiêu nghề là mô tả nghề O*NET (không phải tên nghề). Lịch sử học → trọng số gần đây w = 0,5^k (k = số khóa học sau khóa đó).">
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-5">
            {lr.profile_chunks.some((c) => c.text) ? (<div className="space-y-3">
              {lr.profile_chunks.filter((c) => c.text).map((c) => (
                <div key={c.key}><p className="mb-1 flex items-center gap-2 text-xs text-slate-400">{c.label}{c.has_vector && <span className="font-mono text-[10px] text-emerald-600">vector {lr.vector_dim}d</span>}</p>
                  <p className="line-clamp-3 rounded-lg bg-slate-50 px-3 py-2 font-mono text-xs leading-relaxed text-slate-600">{c.text}</p></div>
              ))}
              <div className="grid grid-cols-3 gap-3 pt-1"><KV k="Model" v={lr.model.split('/')[1]} mono /><KV k="Dimensions" v={lr.vector_dim} mono /><KV k="BPR / NCF" v={lr.cf_mode} mono /></div>
            </div>) : <EmptyState title="No profile chunks" action={<Link to="/profile" className="text-[13px] font-medium text-slate-700 underline">Update User Profile</Link>} />}
          </Card>
          <Card>
            <CardHeader title="Learning History" meta={lr.history.length} info="Sắp theo thời gian; trọng số gần đây dùng cho ItemKNN và 36 cặp chunk (từ vựng, ngữ nghĩa)." />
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
          <RefList title="Semantic · profile chunks" info="Σ hệ số · z của các cặp chunk hồ sơ × chunk khóa (e5-base-v2)" rows={ins.retrieval.by_profile} empty="No profile chunks" />
          <RefList title="Semantic · learned-course chunks" info="Σ hệ số · z của 36 cặp chunk khóa đã học × chunk khóa (e5-base-v2)" rows={ins.retrieval.by_history_semantic} empty="No learning history" />
        </div>
      </Step>

      <Step n={3} title="Component Scoring" info="Điểm thô của từng mô hình trên các khóa chưa học (từ vựng / ngữ nghĩa: z sau hồi quy logistic). Mô hình không có tín hiệu (hằng số) cho z = 0.">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(Object.entries(ins.components) as [ComponentKey, Insights['components'][ComponentKey]][]).map(([c, s]) => (
            <Card key={c} className={clsx('flex flex-col p-5', !s.active && 'opacity-60')}>
              <div className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2 text-sm font-semibold text-slate-900"><CompDot c={c} /><span className="truncate">{s.label}</span></span>
                <GroupBadge group={s.group} />
              </div>
              <div className="mt-4 grid grid-cols-4 gap-2">
                {([['w', s.weight, 0], ['μ', s.mean, 3], ['σ', s.std, 3], ['max', s.max, 3]] as [string, number, number][]).map(([l, v, dd]) => <KV key={l} k={l} v={v.toFixed(dd)} mono />)}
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

      <Step n={4} title="Chunk-pair fusion · logistic regression" info="Từ vựng và ngữ nghĩa: mỗi cặp (chunk truy vấn × chunk khóa ứng viên) cho một điểm, chuẩn hóa z theo người; hệ số hồi quy logistic (học trên val) ghép 36 ô lịch sử + các ô hồ sơ thành 1 điểm. Hệ số âm = ô đó kéo điểm xuống. Bảng: 12 ô có |hệ số| lớn nhất.">
        <div className="grid gap-4 lg:grid-cols-2">
          {(['lexical', 'semantic'] as const).map((fam) => <FusionTable key={fam} fam={fam} rows={ins.fusion[fam]} />)}
        </div>
      </Step>

      <Step n={5} title="CombSUM · z-score sum" info="zᵢ = (sᵢ − μ) / σ tính theo từng người trên khóa chưa học; điểm = z(Σ zᵢ) với trọng số bằng nhau. Bảng là 20 khóa có điểm cao nhất trước re-ranking (z của cả 6 thành phần).">
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-[13px]">
            <thead className="border-b border-slate-100">
              <tr><th className={clsx(th, 'pl-5 text-left')}>#</th><th className={clsx(th, 'text-left')}>Course</th>
                {all.map((c) => <th key={c} className={clsx(th, 'text-right', !comps.includes(c) && 'opacity-40')} title={`z (${COMP_SHORT[c]})`}><span className="inline-flex items-center gap-1.5"><CompDot c={c} />{COMP_SHORT[c]}</span></th>)}
                <th className={clsx(th, 'text-right')}>{MODE_LABEL[d.mode]}</th><th className={clsx(th, 'pr-5 text-left')}>Result</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ins.ranking.map((r, i) => (
                <tr key={r.id} className={clsx(r.status === 'filtered' && 'text-slate-400')}>
                  <td className="py-2 pl-5 pr-3 font-mono text-xs tnum text-slate-400">{i + 1}</td>
                  <td className="max-w-[260px] truncate px-3 py-2"><Link to={`/courses/${r.id}`} className={clsx('hover:text-brand-700', r.status === 'filtered' ? 'text-slate-400 line-through decoration-slate-300' : 'text-slate-700')}>{r.title}</Link></td>
                  {all.map((c) => <td key={c} className={clsx('px-3 py-2 text-right', !comps.includes(c) && 'opacity-40')}><ZCell z={r.z[c]} /></td>)}
                  <td className="px-3 py-2 text-right font-mono font-medium tnum text-slate-900">{r.score.toFixed(3)}</td>
                  <td className="py-2 pl-3 pr-5">{r.status === 'selected' ? <StatusDot tone="green">Top-K · #{r.final_rank}</StatusDot>
                    : r.status === 'filtered' ? <span title={r.filter_reason ?? ''}><StatusDot tone="rose">Filtered</StatusDot></span>
                      : r.status === 'level_deferred' ? <span title={`Cấp độ ${r.level ?? 'không ghi'} – nhường chỗ cho khóa cấp độ thấp hơn`}><StatusDot tone="amber">Level deferred</StatusDot></span>
                        : <StatusDot tone="slate">Below Top-K</StatusDot>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </Step>

      <Step n={6} title="Re-ranking" info={`Loại ${d.n_history} khóa đã học, khóa bị ẩn, khóa trùng lặp; chặn khóa chưa học khóa liền trước trong chuỗi (thay bằng bước kế tiếp của chuỗi) và khóa chưa đủ kỹ năng đầu vào – kỹ năng hiện có phủ ≥ ${Math.round(d.rerank.prereq_min_coverage * 100)}% kỹ năng yêu cầu (thay bằng khóa bắc cầu dạy kỹ năng còn thiếu). Cuối cùng lấy ${d.rerank.pool} khóa hợp lệ điểm cao nhất, khóa vượt trình độ hiện tại (${d.rerank.user_level ?? "chưa học khóa nào"}) xếp sau, cắt Top-${d.items.length}.`}>
        <Card>
          <div className="flex flex-wrap gap-x-5 gap-y-1 border-b border-slate-100 px-5 py-2.5 text-xs tnum text-slate-500">
            <span>Chuỗi: <b className="text-slate-800">{d.rerank.blocked.chain}</b></span>
            <span>Kỹ năng đầu vào: <b className="text-slate-800">{d.rerank.blocked.skills}</b> (bạn có {d.rerank.n_known_skills} kỹ năng)</span>
            <span>Trùng / ẩn: <b className="text-slate-800">{d.rerank.blocked.duplicate + d.rerank.blocked.hidden}</b></span>
            <span>Được thay thế: <b className="text-slate-800">{d.rerank.substituted}</b></span>
          </div>
          {ins.filtered.length === 0 ? <EmptyState title="Nothing filtered at this step" /> : (
            <ul className="divide-y divide-slate-100">
              {ins.filtered.map((f) => (
                <li key={f.id} className="flex gap-3 px-5 py-2.5 text-[13px]">
                  <span className="w-14 shrink-0 pt-px font-mono text-xs tnum text-slate-400">rank {f.position}</span>
                  <div className="min-w-0">
                    <Link to={`/courses/${f.id}`} className="block truncate text-slate-700 hover:text-brand-700">{f.title}</Link>
                    <p className="mt-0.5 text-xs text-slate-500"><span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-rose-500 align-middle" />{f.reason}</p>
                    {f.replaced_by && <p className="mt-0.5 text-xs text-sky-700">→ thay bằng “{f.replaced_by}”</p>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </Step>

      <Step n={7} title={`Top-${d.items.length} · contribution per model`} info="Mỗi cột là zᵢ (trọng số 1) – phần đóng góp thật của từng mô hình vào điểm CombSUM. Đây cũng là cơ sở của phần giải thích cho người dùng.">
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

      <Step n={8} title="Evidence per course" info="Bằng chứng do engine tính cho từng khóa trong Top-K – cùng số liệu đã dùng để xếp hạng: khóa đã học dẫn tới (% chuyển tiếp, số người học chung), cặp chunk đóng góp lớn nhất (thuật ngữ chung BM25 / cosine e5) và mức CF nhân tố ẩn.">
        <Card className="divide-y divide-slate-100">
          {d.items.map((it) => (
            <div key={it.rank} className="px-5 py-4">
              <p className="mb-2.5 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 font-mono text-slate-400">#{it.rank}</span>{it.course.title}</p>
              <EvidenceList item={it} />
            </div>
          ))}
        </Card>
      </Step>

      <section className="pl-11">
        <Card>
          <CardHeader title={`Experimental results · ${d.experiment.name}`} meta={d.experiment.model_version ?? ''} info="scripts/build_hybrid.py tái lập quy trình DaiDien_MoHinh.ipynb trên tập dữ liệu đánh giá cân bằng của báo cáo (20.544 người học, 278 khóa có lượt học: 178 Coursera + 100 Udemy): khóa cuối của mỗi người là đáp án test, xếp hạng mọi khóa chưa học; cấu hình và hệ số chọn trên val. Catalog hiện có 4.114 khóa (thêm 3.836 khóa Coursera tiếng Anh phổ biến, chưa có lượt học) – số liệu này đo trên 278 khóa, chưa đo lại trên catalog mới. Dòng dưới: kết quả của notebook trên tập coursera để đối chiếu." />
          <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-4">
            {([['nDCG@10 · val', d.experiment.val_ndcg10], ['nDCG@10 · test', d.experiment.test_ndcg10], ['HR@10 · test', d.experiment.test_hr10], ['MRR · test', d.experiment.test_mrr]] as [string, number | null][]).map(([l, v]) => (
              <div key={l} className="bg-white px-5 py-4"><p className="text-xs text-slate-400">{l}</p><p className="mt-1 font-mono text-xl font-semibold tnum text-slate-900">{fmt.dec(v, 4)}</p></div>
            ))}
          </div>
        </Card>
      </section>

      <BenchmarkTable />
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

const GROUP_COLOR: Record<string, 'amber' | 'brand' | 'slate' | 'green'> = { CF: 'amber', cf: 'amber', Lexical: 'brand', lexical: 'brand', Semantic: 'brand', semantic: 'brand', Baseline: 'slate', Hybrid: 'green' }

export function GroupBadge({ group }: { group: string }) {
  const label = GROUP_LABEL[group as keyof typeof GROUP_LABEL] ?? group
  return <Badge color={GROUP_COLOR[group] ?? 'slate'}>{label}</Badge>
}

function FusionTable({ fam, rows }: { fam: 'lexical' | 'semantic'; rows: Insights['fusion']['lexical'] }) {
  const top = rows.slice(0, 12)
  const max = Math.max(1e-6, ...top.map((r) => Math.abs(r.coef)))
  return (
    <Card>
      <CardHeader title={fam === 'lexical' ? 'Lexical · BM25 chunk pairs' : 'Semantic · e5-base-v2 chunk pairs'} meta={`${rows.length} cells`} />
      <ul className="space-y-1.5 p-5">
        {top.map((r) => (
          <li key={`${r.side}${r.query}${r.doc}`} className={clsx('grid grid-cols-[1fr_96px_52px] items-center gap-3 text-xs', !r.active && 'opacity-45')} title={r.active ? '' : 'Ô này không có tín hiệu cho người học hiện tại'}>
            <span className="truncate text-slate-600"><span className={clsx('mr-1.5 rounded px-1 py-px text-[10px] font-medium', r.side === 'profile' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500')}>{r.side === 'profile' ? 'profile' : r.agg === 'tong' ? 'Σ hist' : 'max hist'}</span>{r.query_label} → {r.doc_label}</span>
            <div className="relative h-1.5 rounded-full bg-slate-100"><div className="absolute -inset-y-0.5 left-1/2 w-px bg-slate-300" />
              <div className="absolute inset-y-0 rounded-full" style={{ background: r.coef >= 0 ? COMP_COLOR[fam] : '#94a3b8', left: r.coef >= 0 ? '50%' : `${50 - (Math.abs(r.coef) / max) * 50}%`, width: `${(Math.abs(r.coef) / max) * 50}%` }} /></div>
            <span className="text-right font-mono tnum text-slate-600">{r.coef >= 0 ? '+' : ''}{r.coef.toFixed(3)}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

const METRICS = ['val_nDCG@10', 'nDCG@10', 'HR@10', 'HR@5', 'MRR'] as const
const METRIC_LABEL: Record<string, string> = { 'val_nDCG@10': 'val nDCG@10' }

/** Bảng benchmark: đánh giá trên dữ liệu ứng dụng (build_hybrid.py) + đối chiếu notebook tập coursera. */
function BenchmarkTable() {
  const q = useQuery({ queryKey: ['benchmark'], queryFn: api.benchmark, staleTime: 60_000 })
  if (q.isLoading) return <section className="pl-11"><Skeleton className="h-72" /></section>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const b = q.data!
  const best = Math.max(...b.methods.map((m) => m['nDCG@10']))
  return (
    <section className="space-y-4 pl-11">
      <Card className="overflow-hidden">
        <CardHeader title="Benchmark · hybrid vs. its 3 model families" meta="test set" info={`${b.source}. ${b.protocol}. Cột cuối: ${b.notebook_source}.`} />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-[13px]">
            <thead className="border-b border-slate-100">
              <tr><th className={clsx(th, 'pl-5 text-left')}>Method</th><th className={clsx(th, 'text-left')}>Family</th>
                {METRICS.map((m) => <th key={m} className={clsx(th, 'text-right')}>{METRIC_LABEL[m] ?? m}</th>)}
                <th className={clsx(th, 'pr-5 text-right')}>Notebook coursera · test nDCG@10</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {b.methods.map((r) => (
                <tr key={r.key} className={clsx(r.key === 'hybrid' && 'bg-slate-50/80 font-medium')}>
                  <td className="py-2.5 pl-5 pr-3 text-slate-800"><span className="inline-flex items-center gap-2">{r.key in COMP_COLOR ? <CompDot c={r.key as ComponentKey} /> : <span className="w-2" />}{r.name}</span></td>
                  <td className="px-3 py-2.5"><GroupBadge group={r.group} /></td>
                  {METRICS.map((m) => (
                    <td key={m} className={clsx('px-3 py-2.5 text-right font-mono tnum', m === 'nDCG@10' && r[m] === best ? 'font-semibold text-brand-700' : 'text-slate-600')}>{r[m] == null ? '—' : r[m].toFixed(4)}</td>
                  ))}
                  <td className="py-2.5 pl-3 pr-5 text-right font-mono text-xs tnum text-slate-400">{r.notebook_coursera ? r.notebook_coursera.test_ndcg10.toFixed(4) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      {b.paired.length > 0 && (
        <Card>
          <CardHeader title="Paired comparison · 95% bootstrap CI" info="Chênh lệch nDCG@10 test trên CÙNG người học (1.000 lần bootstrap). * = khoảng tin cậy không chứa 0." />
          <ul className="divide-y divide-slate-100 text-[13px]">
            {b.paired.map((x) => (
              <li key={x.a + x.b} className="flex items-center justify-between gap-3 px-5 py-2">
                <span className="text-slate-600">{x.a} − {x.b}</span>
                <span className={clsx('font-mono tnum', x.diff > 0 ? 'text-emerald-700' : 'text-rose-600')}>{x.diff > 0 ? '+' : ''}{x.diff.toFixed(4)} <span className="text-slate-400">[{x.ci95[0].toFixed(4)}, {x.ci95[1].toFixed(4)}]</span>{x.significant ? ' *' : ''}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  )
}
