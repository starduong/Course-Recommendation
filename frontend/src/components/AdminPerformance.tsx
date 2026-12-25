import { useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, Database, Gauge, Pause, Play, Server, Timer } from 'lucide-react'
import { api, type PerfBenchmark, type PerfOverview, type PerfRun, type PerfStepKey } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useToast } from '@/hooks/useToast'
import { COMP_COLOR } from './Recommendation'
import { Button, Card, CardHeader, EmptyState, ErrorState, InfoTip, ListSkeleton, Segmented, Stat, StatGroup, StatusDot, clsx, fmt } from './ui'

/* ───────────────────────── Nhóm bước & màu ─────────────────────────
 * Thứ tự cố định (không đổi theo dữ liệu). 4 màu đầu đã kiểm tra bằng validate_palette.js (light, nền trắng): đạt mọi
 * ngưỡng CVD / normal-vision; aqua dưới 3:1 → luôn có nhãn số (tooltip, bảng). Biểu đồ KHÔNG gồm phần tạo câu Why
 * (yêu cầu 25/12/2026). BM25 / BGE-M3 / Markov trùng màu thành phần ở trang Recommendations. */
type GroupKey = 'data' | 'bm25' | 'bge' | 'mix'
const GROUPS: { key: GroupKey; label: string; color: string; steps: PerfStepKey[]; info: string }[] = [
  { key: 'data', label: 'Database', color: '#00b894', steps: ['runtime_ms', 'context_ms', 'post_ms'], info: 'Kiểm tra phiên bản engine, đọc lịch sử học và hồ sơ từ PostgreSQL, dựng thẻ khóa học cho phản hồi.' },
  { key: 'bm25', label: 'BM25', color: COMP_COLOR.lexical, steps: ['lexical_cells_ms', 'lexical_xgb_ms'], info: '54 ô so khớp từ vựng (BM25) cho mọi khóa, rồi mô hình XGBoost của họ BM25.' },
  { key: 'bge', label: 'BGE-M3', color: COMP_COLOR.semantic, steps: ['semantic_cells_ms', 'semantic_xgb_ms'], info: '54 ô so khớp ngữ nghĩa (cosine BGE-M3) cho mọi khóa, rồi mô hình XGBoost của họ BGE-M3.' },
  { key: 'mix', label: 'Markov', color: COMP_COLOR.markov, steps: ['markov_ms', 'zscore_ms', 'fusion_ms', 'rerank_ms'], info: 'Điểm Markov, chuẩn hóa z, ghép công thức λ, lọc chuỗi / kỹ năng đầu vào.' },
]
const groupMs = (steps: Partial<Record<PerfStepKey, number>>, g: (typeof GROUPS)[number]) => g.steps.reduce((a, k) => a + (steps[k] ?? 0), 0)

const ms = (v: number | null | undefined) => (v == null ? '—' : v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString('en'))
const clock = (s: string) => new Date(s.endsWith('Z') || s.includes('+') ? s : s + 'Z').toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
const duration = (s: number) => (s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`)
function niceMax(v: number) {
  if (v <= 0) return { max: 1, step: 0.25 }
  const raw = v / 5, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw)!
  return { max: Math.ceil(v / step) * step, step }
}
function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [w, setW] = useState(0)
  useLayoutEffect(() => {
    if (!ref.current) return
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
  return [ref, w] as const
}

function Legend({ keys = GROUPS.map((g) => g.key) }: { keys?: GroupKey[] }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
      {GROUPS.filter((g) => keys.includes(g.key)).map((g) => (
        <span key={g.key} className="inline-flex items-center gap-1.5 text-xs text-slate-600">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: g.color }} />{g.label}<InfoTip align="start">{g.info}</InfoTip>
        </span>
      ))}
    </div>
  )
}

/* ───────────────────────── Tab ───────────────────────── */

export function PerformanceTab() {
  const [live, setLive] = useState(true)
  const q = useQuery({ queryKey: ['admin', 'performance'], queryFn: api.adminPerformance, refetchInterval: live ? 5000 : false })
  if (q.isLoading) return <Card><ListSkeleton rows={6} /></Card>
  if (q.isError) return <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card>
  const d = q.data!
  const s = d.summary
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 text-[13px] text-slate-500">
          <span className="relative flex h-2.5 w-2.5">
            {live && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />}
            <span className={clsx('relative inline-flex h-2.5 w-2.5 rounded-full', live ? 'bg-emerald-500' : 'bg-slate-300')} />
          </span>
          <span className="font-medium text-slate-700">{live ? 'Live' : 'Paused'}</span>
          <span className="text-slate-300">·</span>
          <span>Updated {clock(d.generated_at)}</span>
          {live && <span className="text-slate-400">· every 5 s</span>}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setLive(!live)}>{live ? <><Pause className="h-3.5 w-3.5" />Pause</> : <><Play className="h-3.5 w-3.5" />Resume</>}</Button>
        </div>
      </div>

      <StatGroup cols={3}>
        <Stat label="Ranking · p50" icon={<Gauge />} value={<>{ms(s.rank_p50)}<span className="ml-1 text-sm font-medium text-slate-400">ms</span></>}
          hint={`p95 ${ms(s.rank_p95)} ms · last ${s.window} runs`}
          info="Thời gian engine xếp hạng một lần gợi ý: Markov, 54 ô BM25 + 54 ô BGE-M3, XGBoost, chuẩn hóa z, công thức λ, lọc. Đây là cột ms ở tab Activity." />
        <Stat label="Data loading · p50" icon={<Database />} tone="cyan" value={<>{ms(s.data_p50)}<span className="ml-1 text-sm font-medium text-slate-400">ms</span></>}
          hint={`p95 ${ms(s.data_p95)} ms · PostgreSQL`} info="Kiểm tra phiên bản engine / lượt học mới và đọc lịch sử, hồ sơ của người học từ DB trước khi xếp hạng." />
        <Stat label="Recommendations · 24h" icon={<Activity />} tone="green" value={fmt.num(s.runs_24h)}
          hint={`${fmt.num(s.runs_1h)} in last hour · ${fmt.num(s.runs_total)} total`} info="Số lần gợi ý được ghi vào nhật ký (recommendation_runs)." />
      </StatGroup>

      <Card>
        <CardHeader title="Recent recommendation runs" meta={s.window ? `last ${s.window} · ms` : undefined}
          info="Mỗi cột là một lần gợi ý thật, chia theo bước xử lý (đọc dữ liệu và xếp hạng). Rê chuột lên cột để xem chi tiết." />
        <div className="px-5 pb-5 pt-4">
          {d.runs.length ? <><Legend /><RunsChart runs={d.runs} /></>
            : <EmptyState title="No timed runs yet" description="Mở trang Recommendations bằng một tài khoản người học để tạo lần gợi ý đầu tiên." icon={<Timer />} />}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
        <HistoryCard rows={d.by_history} />
        <SystemCard sys={d.system} />
      </div>

      <ApiCard http={d.http} />
      <BenchmarkCard />
    </div>
  )
}

/* ───────────────────────── Biểu đồ cột chồng: các lần gợi ý gần đây ───────────────────────── */

function RunsChart({ runs }: { runs: PerfRun[] }) {
  const [ref, W] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const H = 240, padL = 44, padB = 24, padT = 8
  const totals = runs.map((r) => GROUPS.reduce((a, g) => a + groupMs(r.steps, g), 0))
  const { max, step } = niceMax(Math.max(...totals))
  const plotW = Math.max(0, W - padL), plotH = H - padB - padT
  const slot = runs.length ? plotW / runs.length : 0
  const bw = Math.max(2, Math.min(18, slot - 2))
  const y = (v: number) => padT + plotH - (v / max) * plotH
  const ticks = Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step)
  const xLabels = runs.length > 1 ? [0, Math.floor((runs.length - 1) / 2), runs.length - 1] : [0]
  const hr = hover != null ? runs[hover] : null
  return (
    <div ref={ref} className="relative mt-4 select-none" onMouseLeave={() => setHover(null)}>
      {W > 0 && (
        <svg width={W} height={H} role="img" aria-label="Thời gian từng bước của các lần gợi ý gần đây">
          {ticks.map((t) => (
            <g key={t}>
              <line x1={padL} x2={W} y1={y(t)} y2={y(t)} stroke={t === 0 ? '#cbd5e1' : '#f1f5f9'} />
              <text x={padL - 8} y={y(t)} dy="0.32em" textAnchor="end" className="fill-slate-400 text-[11px] tnum">{t}</text>
            </g>
          ))}
          {runs.map((r, i) => {
            const x = padL + i * slot + (slot - bw) / 2
            let acc = 0
            const segs = GROUPS.map((g) => ({ g, v: groupMs(r.steps, g) })).filter((s) => s.v > 0)
            return (
              <g key={r.id} opacity={hover == null || hover === i ? 1 : 0.45}>
                {segs.map(({ g, v }, j) => {
                  const y0 = y(acc), y1 = y(acc + v)
                  acc += v
                  const h = Math.max(0, y0 - y1)
                  const top = j === segs.length - 1
                  return top && h > 3
                    ? <path key={g.key} d={`M${x},${y0} V${y1 + 3} Q${x},${y1} ${x + 3},${y1} H${x + bw - 3} Q${x + bw},${y1} ${x + bw},${y1 + 3} V${y0} Z`} fill={g.color} stroke="#fff" strokeWidth={1} />
                    : <rect key={g.key} x={x} y={y1} width={bw} height={h} fill={g.color} stroke="#fff" strokeWidth={h > 2 ? 1 : 0} />
                })}
                <rect x={padL + i * slot} y={padT} width={slot} height={plotH} fill="transparent" onMouseEnter={() => setHover(i)} />
              </g>
            )
          })}
          {xLabels.map((i) => (
            <text key={i} x={padL + i * slot + slot / 2} y={H - 6} textAnchor={i === 0 ? 'start' : i === runs.length - 1 ? 'end' : 'middle'} className="fill-slate-400 text-[11px] tnum">{clock(runs[i].created_at)}</text>
          ))}
        </svg>
      )}
      {hr && hover != null && (
        <div className="pointer-events-none absolute top-0 z-10 w-64 rounded-lg bg-slate-900 px-3 py-2.5 text-xs text-slate-100 shadow-pop"
          style={{ left: (() => { const cx = padL + hover * slot + slot / 2; return cx < W / 2 ? cx + bw / 2 + 10 : Math.max(0, cx - bw / 2 - 10 - 256) })() }}>
          <div className="mb-1.5 flex items-center justify-between text-slate-300"><span>Run #{hr.id} · {hr.mode}</span><span className="tnum">{clock(hr.created_at)}</span></div>
          <div className="mb-2 text-slate-400">{hr.n_history} courses learned · {hr.has_profile ? 'profile' : 'no profile'}</div>
          {GROUPS.map((g) => (
            <div key={g.key} className="flex items-center justify-between gap-3 py-px">
              <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: g.color }} />{g.label}</span>
              <span className="tnum">{ms(groupMs(hr.steps, g))} ms</span>
            </div>
          ))}
          <div className="mt-1.5 flex justify-between border-t border-slate-700 pt-1.5 font-semibold"><span>Ranking</span><span className="tnum">{ms(hr.rank_ms)} ms</span></div>
        </div>
      )}
    </div>
  )
}

/* ───────────────────────── Theo số khóa đã học ───────────────────────── */

function HistoryCard({ rows }: { rows: PerfOverview['by_history'] }) {
  const max = Math.max(1, ...rows.map((r) => r.rank_p95 ?? r.rank_p50 ?? 0))
  return (
    <Card>
      <CardHeader title="Ranking time by courses learned" meta="p50 · recent runs"
        info="Thời gian xếp hạng tăng theo số khóa đã học: 36 ô lịch sử so từng khóa đã học với mọi khóa trong catalog. Vạch mảnh là p95." />
      <div className="grid gap-3 px-5 py-5">
        {rows.map((r) => (
          <div key={r.label} className="grid grid-cols-[56px_1fr_120px] items-center gap-3 text-[13px]">
            <span className="tnum text-slate-600">{r.label}</span>
            <div className="relative h-5">
              {r.rank_p50 != null && <div className="absolute inset-y-0 left-0 rounded-r bg-brand-500" style={{ width: `${(r.rank_p50 / max) * 100}%` }} />}
              {r.rank_p95 != null && <div className="absolute inset-y-0 w-0.5 rounded bg-slate-400" style={{ left: `calc(${(r.rank_p95 / max) * 100}% - 1px)` }} />}
              {r.rank_p50 == null && <div className="absolute inset-y-0 left-0 right-0 rounded border border-dashed border-slate-200" />}
            </div>
            <span className="text-right tnum text-slate-500">{r.rank_p50 == null ? 'no runs' : <><span className="font-semibold text-slate-800">{ms(r.rank_p50)} ms</span> · {r.n} runs</>}</span>
          </div>
        ))}
        <p className="text-xs text-slate-400">Courses learned</p>
      </div>
    </Card>
  )
}

/* ───────────────────────── Hệ thống ───────────────────────── */

function Row({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2 text-[13px]">
      <span className="shrink-0 text-slate-500">{k}</span>
      <span className={clsx('min-w-0 truncate text-right font-medium text-slate-800', mono && 'font-mono text-xs')}>{v}</span>
    </div>
  )
}

function SystemCard({ sys }: { sys: PerfOverview['system'] }) {
  const e = sys.engine
  return (
    <Card>
      <CardHeader title="System" info="Trạng thái tiến trình backend đang phục vụ: engine gợi ý, mô hình BGE-M3, PostgreSQL. Số dòng / dung lượng DB làm mới mỗi 30 s." />
      <div className="grid gap-x-6 px-5 py-2 sm:grid-cols-2 [&>div]:divide-y [&>div]:divide-slate-100">
        <div>
          <Row k="Engine" v={e ? <StatusDot tone="green">Ready</StatusDot> : <StatusDot tone={sys.engine_error ? 'rose' : 'amber'}>{sys.engine_error ? 'Error' : 'Loading'}</StatusDot>} />
          <Row k="Catalog" v={e ? `${fmt.num(e.courses)} courses · ${fmt.num(sys.db.chunks)} chunks` : '—'} />
          <Row k="Engine load" v={e?.load_s != null ? `${e.load_s} s · ${e.loaded_at ? clock(e.loaded_at) : ''}` : '—'} />
          <Row k="BGE-M3 encoder" v={sys.encoder.ready ? <StatusDot tone="green">Ready · {sys.encoder.load_s?.toFixed(1)} s</StatusDot> : <StatusDot tone={sys.encoder.error ? 'rose' : 'amber'}>{sys.encoder.error ? 'Error' : 'Not loaded'}</StatusDot>} />
          <Row k="Uptime" v={duration(sys.process.uptime_s)} />
        </div>
        <div>
          <Row k="PostgreSQL · pgvector" v={`${sys.db.version} · ${sys.db.pgvector}`} />
          <Row k="DB ping" v={<span className="tnum">{ms(sys.db.ping_ms)} ms</span>} />
          <Row k="DB size" v={sys.db.size} />
          <Row k="Users" v={<span className="tnum">{fmt.num(sys.db.users)}</span>} />
          <Row k="CPU threads · BLAS" v={<span className="tnum">{sys.process.cpu_threads} · {sys.process.blas_threads ?? '—'}</span>} />
        </div>
      </div>
    </Card>
  )
}

/* ───────────────────────── API ───────────────────────── */

const METHOD_TONE: Record<string, string> = { GET: 'bg-sky-50 text-sky-700', POST: 'bg-emerald-50 text-emerald-700', PUT: 'bg-amber-50 text-amber-700', PATCH: 'bg-violet-50 text-violet-700', DELETE: 'bg-rose-50 text-rose-700' }

function Sparkbars({ values }: { values: number[] }) {
  const max = Math.max(1, ...values)
  return (
    <div className="flex h-7 items-end gap-[2px]" aria-label="Requests per minute, last 15 minutes">
      {values.map((v, i) => <div key={i} title={`${v} req`} className={clsx('w-1.5 rounded-t-sm', v ? 'bg-brand-500' : 'bg-slate-200')} style={{ height: `${Math.max(8, (v / max) * 100)}%` }} />)}
    </div>
  )
}

function ApiCard({ http }: { http: PerfOverview['http'] }) {
  const [all, setAll] = useState(false)
  const rows = all ? http.routes : http.routes.slice(0, 10)
  const maxP95 = Math.max(1, ...http.routes.map((r) => r.p95))
  const l5 = http.last_5min
  return (
    <Card className="overflow-hidden">
      <CardHeader title="API endpoints" meta={`${fmt.num(http.buffer)} requests${http.since ? ` since ${clock(http.since)}` : ''}`}
        info={`Thời gian máy chủ xử lý từng request /api (middleware), giữ ${fmt.num(http.buffer_max)} request gần nhất trong RAM, mất khi khởi động lại. Không gồm các lần trang này tự làm mới.`}
        action={<div className="flex items-center gap-4">
          <div className="hidden text-right text-xs text-slate-500 sm:block">
            <p><span className="font-semibold tnum text-slate-800">{l5.n}</span> req · 5 min</p>
            <p className="tnum">p95 {ms(l5.p95)} ms{l5.errors ? <span className="text-rose-600"> · {l5.errors} errors</span> : null}</p>
          </div>
          <Sparkbars values={http.per_minute} />
        </div>} />
      {http.routes.length === 0 ? <EmptyState title="No requests recorded yet" icon={<Server />} /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-[13px]">
            <thead className="border-b border-slate-100"><tr className="text-xs font-medium text-slate-400">
              <th className="py-2.5 pl-5 pr-3 text-left font-medium">Endpoint</th>
              <th className="px-3 text-right font-medium">Requests</th>
              <th className="px-3 text-right font-medium">p50</th>
              <th className="w-48 px-3 text-left font-medium">p95</th>
              <th className="px-3 text-right font-medium">Max</th>
              <th className="px-3 text-right font-medium">Errors</th>
              <th className="py-2.5 pl-3 pr-5 text-right font-medium">Last</th>
            </tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.method + r.route} className="transition-colors hover:bg-slate-50/70">
                  <td className="py-2.5 pl-5 pr-3"><span className={clsx('mr-2 inline-block w-14 rounded px-1.5 py-0.5 text-center text-[10px] font-bold', METHOD_TONE[r.method] ?? 'bg-slate-100 text-slate-600')}>{r.method}</span><span className="font-mono text-xs text-slate-700">{r.route}</span></td>
                  <td className="px-3 text-right tnum text-slate-600">{fmt.num(r.n)}</td>
                  <td className="px-3 text-right tnum text-slate-800">{ms(r.p50)}</td>
                  <td className="px-3"><div className="flex items-center gap-2"><div className="h-1.5 flex-1 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${Math.max(2, (r.p95 / maxP95) * 100)}%` }} /></div><span className="w-12 text-right tnum text-slate-800">{ms(r.p95)}</span></div></td>
                  <td className="px-3 text-right tnum text-slate-500">{ms(r.max)}</td>
                  <td className={clsx('px-3 text-right tnum', r.errors ? 'font-semibold text-rose-600' : 'text-slate-300')}>{r.errors}</td>
                  <td className="py-2.5 pl-3 pr-5 text-right tnum text-slate-500">{ms(r.last_ms)} <span className="text-slate-300">·</span> {clock(r.last_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {http.routes.length > 10 && (
            <div className="border-t border-slate-100 px-5 py-2.5 text-center">
              <button type="button" onClick={() => setAll(!all)} className="text-xs font-medium text-brand-600 hover:text-brand-700">{all ? 'Show top 10' : `Show all ${http.routes.length} endpoints`}</button>
            </div>
          )}
          <p className="border-t border-slate-100 px-5 py-2 text-[11px] text-slate-400">Times in ms, measured on the server.</p>
        </div>
      )}
    </Card>
  )
}

/* ───────────────────────── Benchmark theo yêu cầu ───────────────────────── */

function BenchmarkCard() {
  const qc = useQueryClient()
  const toast = useToast()
  const [repeats, setRepeats] = useState<'3' | '5' | '10'>('5')
  const cached = qc.getQueryData<PerfBenchmark>(['admin', 'benchmark'])
  const m = useMutation({
    mutationFn: () => api.adminBenchmark(Number(repeats)),
    onSuccess: (b) => qc.setQueryData(['admin', 'benchmark'], b),
    onError: (e) => toast.error(toApiError(e).message),
  })
  const b = m.data ?? cached
  const scale = useMemo(() => (b ? Math.max(...b.rows.map((r) => GROUPS.reduce((a, g) => a + groupMs(r.steps, g), 0))) : 1), [b])
  return (
    <Card className="overflow-hidden">
      <CardHeader title="Engine benchmark" meta={b ? `${fmt.num(b.courses)} courses · median of ${b.repeats} · took ${b.took_s} s · ${clock(b.measured_at)} · ms` : 'ms'}
        info="Đo ngay trên máy chủ: mỗi kiểu người học (tài khoản trống, chỉ hồ sơ, 1 / 5 / 10 / 30 khóa đã học, lấy người học thật gần nhất) chạy chế độ Hybrid n lần, lấy trung vị. Lần chạy đầu để khởi động bị bỏ."
        action={<div className="flex items-center gap-2">
          <Segmented value={repeats} onChange={setRepeats} items={[{ value: '3', label: '×3' }, { value: '5', label: '×5' }, { value: '10', label: '×10' }]} />
          <Button size="sm" onClick={() => m.mutate()} loading={m.isPending}>{m.isPending ? 'Measuring…' : <><Play className="h-3.5 w-3.5" />Run benchmark</>}</Button>
        </div>} />
      {!b ? (
        <EmptyState title="No benchmark yet" icon={<Gauge />} />
      ) : (
        <>
          <div className="px-5 pt-4"><Legend /></div>
          <div className="overflow-x-auto">
            <table className="mt-2 w-full min-w-[920px] text-[13px]">
              <thead className="border-b border-slate-100"><tr className="text-xs text-slate-400">
                <th className="py-2.5 pl-5 pr-3 text-left font-medium">Learner</th>
                <th className="w-[26%] px-3 text-left font-medium">Breakdown</th>
                {GROUPS.map((g) => <th key={g.key} className="px-2 text-right font-medium"><span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: g.color }} />{g.label}</span></th>)}
                <th className="px-3 text-right font-medium text-slate-600">Ranking</th>
                <th className="py-2.5 pl-3 pr-5 text-right font-medium">p95</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {b.rows.map((r) => (
                  <tr key={r.key} className="transition-colors hover:bg-slate-50/70">
                    <td className="py-3 pl-5 pr-3">
                      <p className="font-medium text-slate-800">{r.label}</p>
                      <p className="text-xs text-slate-400">{r.has_profile ? 'with profile' : 'no profile'} · {fmt.num(r.n_candidates)} candidates</p>
                    </td>
                    <td className="px-3">
                      <div className="flex h-3 overflow-hidden rounded-sm bg-slate-50" style={{ width: '100%' }}>
                        {GROUPS.map((g) => { const v = groupMs(r.steps, g); return v > 0 ? <div key={g.key} title={`${g.label}: ${ms(v)} ms`} className="h-full border-r-2 border-white last:border-r-0" style={{ width: `${(v / scale) * 100}%`, background: g.color }} /> : null })}
                      </div>
                    </td>
                    {GROUPS.map((g) => <td key={g.key} className="px-2 text-right tnum text-slate-600">{ms(groupMs(r.steps, g))}</td>)}
                    <td className="px-3 text-right tnum font-semibold text-ink">{ms(r.rank_ms)}</td>
                    <td className="py-3 pl-3 pr-5 text-right tnum text-slate-500">{ms(r.rank_p95)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  )
}
