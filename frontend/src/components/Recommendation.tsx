import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, Briefcase, ChevronDown, Sparkles } from 'lucide-react'
import type { ComponentKey, RecItem } from '@/types'
import type { LlmState } from '@/hooks/useLlmExplanations'
import { Badge, InfoTip, clsx, fmt } from './ui'
import { CourseMeta, SaveButton, StatusBadge } from './CourseCard'
import { CourseThumb, PartnerMark } from './visual'

/**
 * Màu định danh cho 6 thành phần hybrid – thứ tự cố định, đã kiểm tra bằng validator
 * (lightness band, chroma, CVD ΔE ≥ 9.1, normal-vision ΔE ≥ 19.6). Luôn đi kèm nhãn chữ.
 */
export const COMP_COLOR: Record<ComponentKey, string> = {
  bm25: '#2a78d6', bge: '#eb6834', ho_so: '#1baf7a', ncf: '#eda100', chuyen: '#e87ba4', pho_bien: '#6250d6',
}
export const COMP_SHORT: Record<ComponentKey, string> = {
  bm25: 'BM25', bge: 'BGE', ho_so: 'User Profile (BGE)', ncf: 'NCF', chuyen: 'Markov Order-1', pho_bien: 'MostPop',
}

export function CompDot({ c, className }: { c: ComponentKey; className?: string }) {
  return <span className={clsx('inline-block h-2 w-2 shrink-0 rounded-full', className)} style={{ background: COMP_COLOR[c] }} />
}

/** Thanh đóng góp từng thành phần (w · z) vào điểm lai – giá trị thật từ engine. */
export function ContributionBars({ item }: { item: RecItem }) {
  const comps = Object.entries(item.components) as [ComponentKey, RecItem['components'][ComponentKey]][]
  const max = Math.max(0.5, ...comps.map(([, c]) => Math.abs(c.contribution)))
  return (
    <div className="space-y-2">
      {comps.map(([k, c]) => (
        <div key={k} className="grid grid-cols-[minmax(0,128px)_1fr_48px] items-center gap-3 text-xs" title={c.label}>
          <span className="flex min-w-0 items-center gap-2 text-slate-600"><CompDot c={k} /><span className="truncate">{COMP_SHORT[k]}</span></span>
          <div className="relative h-1.5 rounded-full bg-slate-100">
            <div className="absolute -inset-y-0.5 left-1/2 w-px bg-slate-300" />
            <div className="absolute inset-y-0 rounded-full"
              style={{
                background: COMP_COLOR[k], opacity: c.contribution < 0 ? 0.5 : 1,
                left: c.contribution >= 0 ? '50%' : `${50 - (Math.abs(c.contribution) / max) * 50}%`,
                width: `${(Math.abs(c.contribution) / max) * 50}%`,
              }} />
          </div>
          <span className={clsx('text-right font-mono tnum', c.contribution >= 0 ? 'text-slate-700' : 'text-slate-400')}>
            {c.contribution >= 0 ? '+' : ''}{c.contribution.toFixed(2)}
          </span>
        </div>
      ))}
    </div>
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

export function RecommendationCard({ item, showTech = true, llm }: { item: RecItem; showTech?: boolean; llm?: LlmState }) {
  const [open, setOpen] = useState(false)
  const ai = llm?.state === 'ready' ? llm.data : null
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

          {ai ? <AiExplanation summary={ai.summary!} bullets={ai.bullets} model={ai.model} showTech={showTech} /> : item.reasons.length > 0 && (
            <ul className="mt-4 space-y-1">
              {item.reasons.slice(0, 2).map((r, i) => (
                <li key={i} className="flex items-start gap-2.5 text-[13px] leading-relaxed text-slate-600">
                  <CompDot c={r.component} className="mt-[7px]" />
                  <span>{r.text}</span>
                </li>
              ))}
            </ul>
          )}
          {llm?.state === 'loading' && (
            <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-slate-400" role="status">
              <Sparkles className="h-3.5 w-3.5 animate-pulse text-brand-500" />Writing AI explanation…
            </p>
          )}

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
              {showTech && <InfoTip>Hybrid score = Σ wᵢ·zᵢ; z là z-score theo từng người học trên các khóa chưa học. Hạng trước re-ranking: {item.position_before_rerank}.</InfoTip>}
            </p>
            <ContributionBars item={item} />
            {showTech && <p className="mt-3 text-xs text-slate-400">Hybrid score <span className="font-mono font-medium tnum text-slate-700">{item.score.toFixed(3)}</span></p>}
            {/* Có câu AI → hiện TOÀN BỘ bằng chứng gốc của engine để người xem đối chiếu; không thì như cũ (từ lý do thứ 3) */}
            {(ai ? item.reasons.length > 0 : item.reasons.length > 2) && (
              <>
                {ai && <p className="mb-2 mt-5 text-xs font-medium text-slate-500">System evidence (computed by the engine)</p>}
                <ul className={clsx('space-y-1 text-[13px] text-slate-600', !ai && 'mt-4')}>
                  {item.reasons.slice(ai ? 0 : 2).map((r, i) => <li key={i} className="flex items-start gap-2.5"><CompDot c={r.component} className="mt-[7px]" />{r.text}</li>)}
                </ul>
              </>
            )}
          </div>
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-6">
              <Metric label="Profile similarity" value={fmt.dec(item.profile_similarity)}
                hint={item.profile_percentile != null ? `Top ${100 - Math.round(item.profile_percentile)}%` : 'No profile vector'} />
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

/** Lời giải thích do Gemini diễn đạt lại từ dữ kiện của engine (mọi con số / tên khóa đã được kiểm tra ở backend). */
function AiExplanation({ summary, bullets, model, showTech }: { summary: string; bullets: string[]; model: string | null; showTech: boolean }) {
  return (
    <div className="mt-4 animate-fade-in">
      <p className="text-[13.5px] font-medium leading-relaxed text-slate-800">{summary}</p>
      {bullets.length > 0 && (
        <ul className="mt-1.5 space-y-1">
          {bullets.map((b, i) => (
            <li key={i} className="flex items-start gap-2.5 text-[13px] leading-relaxed text-slate-600">
              <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
              <span>{b}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 inline-flex items-center gap-1.5 text-[11px] text-slate-400">
        <Sparkles className="h-3 w-3 text-brand-500" />AI explanation · based on system data
        {showTech && <InfoTip side="top">{`Gemini${model ? ` (${model})` : ''} chỉ diễn đạt lại dữ kiện do engine tính; mọi con số và tên khóa đã được kiểm tra tự động. Số liệu gốc ở mục “Why this course”.`}</InfoTip>}
      </p>
    </div>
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
