import type { CSSProperties, ReactNode } from 'react'
import {
  Atom, BarChart3, BookOpen, Briefcase, Code2, HeartPulse, Languages, Palette, Server, Sigma, Sprout, Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import clsx from 'clsx'
import { courseCover } from './covers'

/**
 * Nhận diện màu theo lĩnh vực (domain) của khóa học – chỉ mang tính trình bày,
 * dùng lĩnh vực đầu tiên trong `courses.domain` (dạng "A; B").
 */
export type DomainTheme = { name: string; from: string; to: string; soft: string; text: string; icon: LucideIcon }

const THEMES: Record<string, Omit<DomainTheme, 'name'>> = {
  'Business': { from: '#0b4fbf', to: '#3d8bff', soft: '#e8f1ff', text: '#0b4fbf', icon: Briefcase },
  'Computer Science': { from: '#4527a0', to: '#7c5cff', soft: '#efebff', text: '#4527a0', icon: Code2 },
  'Data Science': { from: '#00796b', to: '#26c6a8', soft: '#e3f7f2', text: '#00695c', icon: BarChart3 },
  'Information Technology': { from: '#0e5f86', to: '#29a8e0', soft: '#e3f4fc', text: '#0e5f86', icon: Server },
  'Social Sciences': { from: '#b3401b', to: '#f2835a', soft: '#fdeee8', text: '#a8391a', icon: Users },
  'Arts and Humanities': { from: '#a3195b', to: '#ec5f9c', soft: '#fdebf3', text: '#a3195b', icon: Palette },
  'Health': { from: '#b71c3c', to: '#f2617c', soft: '#fdecef', text: '#a81a37', icon: HeartPulse },
  'Language Learning': { from: '#9a5b00', to: '#f2b233', soft: '#fdf4e0', text: '#8a5100', icon: Languages },
  'Personal Development': { from: '#2e7d32', to: '#7bc96f', soft: '#eaf6e8', text: '#2e6b31', icon: Sprout },
  'Physical Science and Engineering': { from: '#37474f', to: '#78909c', soft: '#edf1f3', text: '#37474f', icon: Atom },
  'Math and Logic': { from: '#283593', to: '#5c6bc0', soft: '#eceefb', text: '#283593', icon: Sigma },
  // khóa Udemy (tập dữ liệu cân bằng): toàn bộ thuộc lĩnh vực Development
  'Development': { from: '#5b21b6', to: '#a78bfa', soft: '#f3efff', text: '#5b21b6', icon: Code2 },
}
const FALLBACK: Omit<DomainTheme, 'name'> = { from: '#0047b3', to: '#1f66e5', soft: '#eef4ff', text: '#0047b3', icon: BookOpen }

export function domainTheme(domain: string | null | undefined): DomainTheme {
  const name = (domain ?? '').split(';')[0].trim()
  return { name: name || 'Course', ...(THEMES[name] ?? FALLBACK) }
}

export const DOMAIN_NAMES = Object.keys(THEMES)

export function gradient(t: { from: string; to: string }, angle = 135): CSSProperties {
  return { backgroundImage: `linear-gradient(${angle}deg, ${t.from} 0%, ${t.to} 100%)` }
}

/** Ảnh bìa minh họa cho khóa học: gradient theo lĩnh vực + họa tiết + biểu tượng. */
const PATTERNS = [
  ['-right-6 -top-10 h-32 w-32 rounded-full bg-white/10', '-bottom-12 left-1/3 h-28 w-28 rounded-full bg-white/10', 'bottom-3 right-4 h-10 w-10 rotate-12 rounded-xl border-2 border-white/15'],
  ['-left-8 -top-12 h-36 w-36 rounded-full bg-white/10', '-bottom-10 -right-6 h-32 w-32 rounded-full bg-black/10', 'right-6 top-5 h-8 w-8 rotate-45 rounded-lg border-2 border-white/20'],
  ['right-1/4 -top-16 h-40 w-40 rounded-full bg-white/10', '-bottom-8 -right-10 h-28 w-28 rounded-3xl rotate-12 bg-white/10', 'left-1/2 top-4 h-3 w-3 rounded-full bg-white/30'],
]

/**
 * Ảnh bìa minh họa cho khóa học: ảnh thật theo chủ đề (xem covers.ts) nếu có `title`,
 * ngược lại gradient theo lĩnh vực + họa tiết (biến thể theo `seed`) + biểu tượng.
 */
export function CourseThumb({ domain, title, className, size = 'md', seed = 0, children }: { domain: string | null | undefined; title?: string | null; className?: string; size?: 'sm' | 'md' | 'lg'; seed?: number; children?: ReactNode }) {
  const t = domainTheme(domain)
  const I = t.icon
  const pat = PATTERNS[Math.abs(seed) % PATTERNS.length]
  const src = title ? courseCover(title, domain, seed) : null
  if (src) return (
    <div className={clsx('relative isolate overflow-hidden', className)} style={{ background: t.soft }} aria-hidden={!children}>
      <img src={src} alt="" loading="lazy" decoding="async" className="absolute inset-0 -z-10 h-full w-full object-cover" />
      {size !== 'sm' && <span className="absolute inset-0 -z-10 bg-gradient-to-t from-black/35 via-transparent to-black/10" />}
      {children}
    </div>
  )
  return (
    <div className={clsx('relative isolate overflow-hidden', className)} style={gradient(t, [135, 160, 115][Math.abs(seed) % 3])} aria-hidden={!children}>
      {pat.map((c) => <span key={c} className={clsx('absolute', c)} />)}
      <I className={clsx('absolute text-white/90', { sm: 'left-1/2 top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2', md: 'bottom-4 left-4 h-8 w-8', lg: 'bottom-6 left-6 h-12 w-12' }[size])} strokeWidth={1.75} />
      {children}
    </div>
  )
}

const PARTNER_TONES = ['#0056d2', '#00796b', '#4527a0', '#b3401b', '#a3195b', '#0e5f86', '#2e7d32', '#9a5b00']
/** Biểu tượng chữ viết tắt của đơn vị cung cấp khóa học. */
export function PartnerMark({ name, className }: { name: string | null | undefined; className?: string }) {
  const n = (name ?? '?').trim()
  const words = n.replace(/[^\p{L}\p{N}\s.]/gu, ' ').split(/\s+/).filter((w) => w && !/^(of|the|and|at|de)$/i.test(w))
  const ini = (words.length > 1 ? words[0][0] + words[1][0] : n.slice(0, 2)).toUpperCase()
  let h = 0
  for (const ch of n) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return (
    <span className={clsx('inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-[10px] font-bold text-white', className)}
      style={{ background: PARTNER_TONES[h % PARTNER_TONES.length] }} aria-hidden>{ini}</span>
  )
}

/** Chip lĩnh vực có màu. */
export function DomainChip({ domain, active, onClick, count }: { domain: string; active?: boolean; onClick?: () => void; count?: number }) {
  const t = domainTheme(domain)
  const I = t.icon
  const cls = 'inline-flex h-9 shrink-0 items-center gap-2 rounded-full border px-3.5 text-[13px] font-semibold transition-all'
  const style: CSSProperties = active ? { ...gradient(t), color: '#fff', borderColor: 'transparent' } : { background: t.soft, color: t.text, borderColor: 'transparent' }
  const body = <><I className="h-4 w-4" />{t.name}{count != null && <span className="tnum opacity-60">{count}</span>}</>
  return onClick
    ? <button type="button" onClick={onClick} aria-pressed={active} className={clsx(cls, 'hover:-translate-y-px hover:shadow-pop')} style={style}>{body}</button>
    : <span className={cls} style={style}>{body}</span>
}

/** Pill điểm Match (percentile) có màu theo mức. */
export function MatchPill({ value, className }: { value: number; className?: string }) {
  const v = Math.round(value)
  const tone = v >= 90 ? 'bg-emerald-500' : v >= 70 ? 'bg-brand-600' : 'bg-slate-500'
  return (
    <span className={clsx('inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-bold tnum text-white shadow-sm', tone, className)}
      title="Match: percentile rank among candidate courses">{v}% match</span>
  )
}
