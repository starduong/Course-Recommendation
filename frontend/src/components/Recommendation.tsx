import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowRightLeft, Briefcase, ChevronDown } from 'lucide-react'
import type { ReactNode } from 'react'
import type { ComponentKey, ComponentScore, MethodGroup, RecItem, RecMode, RecSubstitute } from '@/types'
import { Badge, InfoTip, clsx, fmt } from './ui'
import { CourseMeta, SaveButton, StatusBadge } from './CourseCard'
import { CourseThumb, PartnerMark } from './visual'

/**
 * Màu định danh cho 5 thành phần của Lai CombSUM – dùng lại các màu đã kiểm tra bằng validator
 * (lightness band, chroma, CVD ΔE ≥ 9.1, normal-vision ΔE ≥ 19.6). Luôn đi kèm nhãn chữ.
 */
export const COMP_COLOR: Record<ComponentKey, string> = {
  itemknn: '#6250d6', bpr: '#1baf7a', ncf: '#eda100', lexical: '#2a78d6', semantic: '#eb6834',
}
export const COMP_SHORT: Record<ComponentKey, string> = {
  itemknn: 'ItemKNN', bpr: 'BPR-MF', ncf: 'NCF', lexical: 'Lexical (BM25)', semantic: 'Semantic (e5)',
}
/** 3 họ mô hình của lai: CF (ItemKNN, BPR-MF, NCF), từ vựng, ngữ nghĩa. */
export const GROUP_COLOR: Record<MethodGroup, string> = { cf: '#eda100', lexical: '#2a78d6', semantic: '#eb6834' }
export const GROUP_LABEL: Record<MethodGroup, string> = { cf: 'Collaborative', lexical: 'Lexical', semantic: 'Semantic' }
export const MODE_LABEL: Record<RecMode, string> = { hybrid: 'Hybrid', cf: 'CF', lexical: 'Lexical', semantic: 'Semantic' }

export function CompDot({ c, className }: { c: ComponentKey; className?: string }) {
  return <span className={clsx('inline-block h-2 w-2 shrink-0 rounded-full', className)} style={{ background: COMP_COLOR[c] ?? '#94a3b8' }} />
}

function Bar({ label, color, value, max, dot }: { label: string; color: string; value: number; max: number; dot?: ReactNode }) {
  return (
    <div className="grid grid-cols-[minmax(0,128px)_1fr_48px] items-center gap-3 text-xs" title={label}>
      <span className="flex min-w-0 items-center gap-2 text-slate-600">{dot}<span className="truncate">{label}</span></span>
      <div className="relative h-1.5 rounded-full bg-slate-100">
        <div className="absolute -inset-y-0.5 left-1/2 w-px bg-slate-300" />
        <div className="absolute inset-y-0 rounded-full"
          style={{
            background: color, opacity: value < 0 ? 0.5 : 1,
            left: value >= 0 ? '50%' : `${50 - (Math.abs(value) / max) * 50}%`,
            width: `${(Math.abs(value) / max) * 50}%`,
          }} />
      </div>
      <span className={clsx('text-right font-mono tnum', value >= 0 ? 'text-slate-700' : 'text-slate-400')}>{value >= 0 ? '+' : ''}{value.toFixed(2)}</span>
    </div>
  )
}

/** Đóng góp vào điểm CombSUM: theo 3 họ (CF / từ vựng / ngữ nghĩa), rồi chi tiết từng mô hình (z-score, trọng số 1). */
export function ContributionBars({ item }: { item: RecItem }) {
  const comps = Object.entries(item.components).filter(([, c]) => c) as [ComponentKey, ComponentScore][]
  const groups = Object.entries(item.groups ?? {}) as [MethodGroup, number][]
  const max = Math.max(0.5, ...comps.map(([, c]) => Math.abs(c.contribution)), ...groups.map(([, v]) => Math.abs(v)))
  return (
    <div className="space-y-2">
      {groups.length > 1 && <>
        {groups.map(([g, v]) => <Bar key={g} label={GROUP_LABEL[g]} color={GROUP_COLOR[g]} value={v} max={max}
          dot={<span className="inline-block h-2 w-2 shrink-0 rounded-sm" style={{ background: GROUP_COLOR[g] }} />} />)}
        <div className="!my-3 border-t border-dashed border-slate-200" />
      </>}
      {comps.map(([k, c]) => <Bar key={k} label={COMP_SHORT[k]} color={COMP_COLOR[k]} value={c.contribution} max={max} dot={<CompDot c={k} />} />)}
    </div>
  )
}

/** Bằng chứng của engine – mỗi dòng là một phép tính thật: người học chung, cặp chunk (từ khóa / cosine), CF nhân tố ẩn. */
export function EvidenceList({ item }: { item: RecItem }) {
  if (!item.reasons.length) return null
  return (
    <ul className="space-y-2.5 text-[13px] text-slate-600">
      {item.reasons.map((r, i) => {
        const ev = r.evidence
        return (
          <li key={i} className="flex items-start gap-2.5">
            <CompDot c={r.component} className="mt-[7px]" />
            <div className="min-w-0">
              <p>{r.text}</p>
              {ev?.terms && ev.terms.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">{ev.terms.map((t) => <span key={t} className="rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[11px] text-sky-800">{t}</span>)}</div>
              )}
              {ev?.family && (
                <p className="mt-1 text-[11px] text-slate-400">
                  cặp chunk {ev.query_label} → {ev.doc_label} · hệ số {Number(ev.coef).toFixed(3)} · z {Number(ev.z).toFixed(2)}
                  {ev.aggregation ? ` · gộp ${ev.aggregation === 'tong' ? 'tổng' : 'max'}` : ''}
                </p>
              )}
              {ev?.doc_snippet && ev.family === 'semantic' && <p className="mt-1 line-clamp-2 text-[11.5px] italic text-slate-400">“{ev.doc_snippet}”</p>}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

export function MatchRing({ value, size = 48 }: { value: number; size?: number }) {
  const stroke = size >= 44 ? 4 : 3
  const r = (size - stroke * 2) / 2, c = 2 * Math.PI * r
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} title="Match: percentile rank among candidate courses" aria-label={`Match ${Math.round(value)}`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#eef0f3" strokeWidth={stroke} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={value >= 90 ? '#10b981' : '#0056d2'} strokeWidth={stroke} fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - value / 100)} className="transition-all duration-700" />
      </svg>
      <span className={clsx('absolute inset-0 flex items-center justify-center font-semibold tnum text-slate-900', size >= 44 ? 'text-[13px]' : 'text-xs')}>{Math.round(value)}</span>
    </div>
  )
}

const CAREER_EN: Record<string, string> = { Cao: 'High', 'Trung bình': 'Medium', 'Thấp': 'Low' }

/**
 * Thẻ gợi ý: 2 bằng chứng mạnh nhất của engine ngay trên thẻ; mục "Why this course" mở ra đóng góp từng mô hình
 * (theo 3 họ CF / từ vựng / ngữ nghĩa) và toàn bộ bằng chứng (cặp chunk, từ khóa chung, cosine, % chuyển tiếp…).
 */
/** Ghi chú khi khóa được đưa vào thay cho một khóa bị luật tiên quyết / chuỗi chặn. */
function SubstituteNote({ s }: { s: RecSubstitute }) {
  return (
    <p className="mt-2.5 flex items-start gap-1.5 rounded-md bg-sky-50 px-2.5 py-1.5 text-xs text-sky-800" title={s.reason}>
      <ArrowRightLeft className="mt-px h-3.5 w-3.5 shrink-0" />
      <span>
        {s.kind === 'chain'
          ? <>Học trước khóa này: đây là bước kế tiếp của chuỗi chứa “{s.title}” (bạn chưa học khóa trước của nó).</>
          : <>Khóa bắc cầu cho “{s.title}”: dạy {s.skills_covered.length ? s.skills_covered.join(', ') : 'kỹ năng'} mà khóa đó yêu cầu và bạn chưa có.</>}
      </span>
    </p>
  )
}

export function RecommendationCard({ item, showTech = true }: { item: RecItem; showTech?: boolean }) {
  const [open, setOpen] = useState(false)
  const c = item.course
  const career = item.career_alignment
  return (
    <article className="animate-fade-in overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card transition-shadow hover:shadow-pop">
      <div className="flex gap-4 p-4 sm:gap-5">
        <Link to={`/courses/${c.id}`} className="hidden shrink-0 sm:block" tabIndex={-1} aria-hidden>
          <CourseThumb domain={c.domain} title={c.title} seed={c.id} className="h-[104px] w-36 rounded-lg">
            <span className="absolute left-2 top-2 flex h-7 min-w-7 items-center justify-center rounded-full bg-white px-1.5 text-xs font-bold tnum text-ink shadow-sm">#{item.rank}</span>
          </CourseThumb>
        </Link>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="mb-1 flex min-w-0 items-center gap-2 text-xs font-medium text-slate-600"><PartnerMark name={c.partner} className="h-5 w-5 text-[9px]" /><span className="truncate">{c.partner}{c.series && <span className="text-slate-400"> · {c.series} {c.series_order}</span>}</span></p>
              <Link to={`/courses/${c.id}`} className="text-base font-bold leading-snug text-ink hover:text-brand-700 hover:underline"><span className="mr-1.5 text-slate-400 sm:hidden">#{item.rank}</span>{c.title}</Link>
              <CourseMeta course={c} className="mt-1.5" />
            </div>
            <div className="flex shrink-0 items-start gap-1">
              <MatchRing value={item.match_percentile} />
              <SaveButton course={c} />
            </div>
          </div>

          {item.substitute_for && <SubstituteNote s={item.substitute_for} />}
          <TopSignals item={item} />

          <div className="mt-4 flex flex-wrap items-center gap-1.5">
            <StatusBadge status={c.status} />
            {career && (
              <Badge color={career.level === 'Cao' ? 'green' : 'slate'}><Briefcase />Career fit · {CAREER_EN[career.level] ?? career.level}</Badge>
            )}
            {item.missing_prerequisite_skills.length > 0 && (
              <span title={item.missing_prerequisite_skills.join(', ')}><Badge color="amber"><AlertCircle />{item.missing_prerequisite_skills.length} prerequisite skill{item.missing_prerequisite_skills.length > 1 && 's'}</Badge></span>
            )}
            {item.interests_matched.slice(0, 3).map((s) => <Badge key={s}>{s}</Badge>)}
            {item.interests_matched.length > 3 && <span className="text-xs text-slate-400">+{item.interests_matched.length - 3}</span>}
            <button onClick={() => setOpen((v) => !v)} aria-expanded={open}
              className="ml-auto inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] font-semibold text-brand-600 transition-colors hover:bg-brand-50 hover:text-brand-800">
              Why this course<ChevronDown className={clsx('h-4 w-4 transition-transform', open && 'rotate-180')} />
            </button>
          </div>
        </div>
      </div>

      {open && (
        <div className="grid animate-fade-in gap-8 border-t border-slate-100 bg-brand-50/40 px-5 py-5 sm:pl-[180px] lg:grid-cols-2">
          <div>
            <p className="mb-3 flex items-center gap-1.5 text-xs font-medium text-slate-500">
              Contribution to Relevance Score
              {showTech && <InfoTip>CombSUM: điểm = z(Σ zᵢ) – mỗi mô hình là z-score theo từng người học trên các khóa chưa học, trọng số bằng nhau. Từ vựng / ngữ nghĩa = z(Σ hệ số · z của từng cặp chunk). Hạng trước re-ranking: {item.position_before_rerank}.</InfoTip>}
            </p>
            <ContributionBars item={item} />
            {showTech && <p className="mt-3 text-xs text-slate-400">Score <span className="font-mono font-medium tnum text-slate-700">{item.score.toFixed(3)}</span></p>}
            {item.reasons.length > 0 && (
              <>
                <p className="mb-2 mt-5 text-xs font-medium text-slate-500">System evidence (computed by the engine)</p>
                <EvidenceList item={item} />
              </>
            )}
          </div>
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-6">
              <Metric label="Profile match (semantic)" value={fmt.dec(item.profile_similarity)}
                hint={item.profile_percentile != null ? `Top ${Math.max(1, 100 - Math.round(item.profile_percentile))}% of candidates` : 'No profile chunks'} />
              <Metric label="Career Goal similarity" value={fmt.dec(career?.cosine)}
                hint={career ? `Percentile ${Math.round(career.percentile)}` : 'Not set'} />
            </div>
            {item.skills_to_gain.length > 0 && (
              <div>
                <p className="mb-2 text-xs font-medium text-slate-500">Skills you’ll gain</p>
                <div className="flex flex-wrap gap-1.5">{item.skills_to_gain.map((s) => <Badge key={s}>{s}</Badge>)}</div>
              </div>
            )}
            {item.missing_prerequisite_skills.length > 0 && (
              <div>
                <p className="mb-2 text-xs font-medium text-slate-500">Missing prerequisite skills</p>
                <div className="flex flex-wrap gap-1.5">{item.missing_prerequisite_skills.map((s) => <Badge key={s} color="amber">{s}</Badge>)}</div>
              </div>
            )}
          </div>
        </div>
      )}
    </article>
  )
}

/** 2 bằng chứng mạnh nhất của engine (cùng số liệu đã dùng để xếp hạng) – đầy đủ ở mục "Why this course". */
function TopSignals({ item }: { item: RecItem }) {
  const top = item.reasons.slice(0, 2)
  if (!top.length) return null
  return (
    <ul className="mt-3 space-y-1">
      {top.map((r, i) => (
        <li key={i} className="flex items-start gap-2.5 text-[13px] leading-relaxed text-slate-700">
          <CompDot c={r.component} className="mt-[7px]" /><span>{r.text}</span>
        </li>
      ))}
    </ul>
  )
}

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div>
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-0.5 font-mono text-lg font-semibold tnum text-slate-900">{value}</p>
      <p className="text-xs text-slate-400">{hint}</p>
    </div>
  )
}
