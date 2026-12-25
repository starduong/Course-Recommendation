import clsx from 'clsx'
import { AlertTriangle, ChevronLeft, ChevronRight, Info, Inbox, Loader2, MoreHorizontal, RefreshCw, X } from 'lucide-react'
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { toApiError } from '@/api/client'

export { clsx }

/* ───────────────────────── Button ───────────────────────── */

type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline'
type BtnSize = 'sm' | 'md' | 'lg' | 'icon'
export function Button({ variant = 'primary', size = 'md', loading, className, children, disabled, ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: BtnSize; loading?: boolean }) {
  return (
    <button
      {...p}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex shrink-0 select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-md font-semibold transition-colors duration-150',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 focus-visible:ring-offset-1',
        'disabled:pointer-events-none disabled:opacity-50',
        { sm: 'h-8 px-2.5 text-[13px]', md: 'h-9 px-3.5 text-sm', lg: 'h-11 px-5 text-sm', icon: 'h-8 w-8 p-0' }[size],
        {
          primary: 'bg-brand-600 text-white hover:bg-brand-700 active:bg-brand-800',
          secondary: 'bg-slate-900 text-white hover:bg-slate-800',
          outline: 'border border-brand-600 bg-white text-brand-700 hover:bg-brand-50',
          ghost: 'text-slate-600 hover:bg-brand-50 hover:text-brand-700',
          danger: 'bg-rose-600 text-white hover:bg-rose-700',
        }[variant],
        className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  )
}

/* ───────────────────────── Surfaces ───────────────────────── */

export function Card({ className, children, ...p }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div {...p} className={clsx('min-w-0 rounded-xl border border-slate-200/80 bg-white shadow-card', className)}>{children}</div>
}

/** Tiêu đề khối trong Card: tiêu đề ngắn + (tuỳ chọn) tooltip giải thích + hành động. */
export function CardHeader({ title, info, meta, action, className }: { title: ReactNode; info?: ReactNode; meta?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={clsx('flex min-h-[52px] items-center justify-between gap-4 border-b border-slate-100 px-5 py-3', className)}>
      <div className="flex min-w-0 items-center gap-1.5">
        <h3 className="truncate text-[15px] font-bold text-ink">{title}</h3>
        {info && <InfoTip>{info}</InfoTip>}
        {meta != null && <span className="ml-1 text-xs tnum text-slate-400">{meta}</span>}
      </div>
      {action}
    </div>
  )
}

/* ───────────────────────── Tooltip / Menu ───────────────────────── */

/** Tooltip nhỏ cho thông tin phụ – thay cho các đoạn mô tả dài. Hover hoặc focus để xem. */
export function InfoTip({ children, side = 'bottom', align = 'center', className }: { children: ReactNode; side?: 'bottom' | 'top'; align?: 'center' | 'start' | 'end'; className?: string }) {
  return (
    <span className={clsx('group/tip relative inline-flex', className)}>
      {/* span (không phải button) để không thành control của <label> bao ngoài (Field): bấm tiêu đề vẫn focus ô nhập. */}
      <span role="button" tabIndex={0} data-infotip aria-label="Thông tin" className="cursor-help rounded text-slate-400 outline-none transition-colors hover:text-slate-600 focus-visible:text-slate-600 focus-visible:ring-2 focus-visible:ring-brand-500/40">
        <Info className="h-3.5 w-3.5" />
      </span>
      {/* `hidden` (không phải `invisible`) để tooltip không làm tràn trang theo chiều ngang khi ẩn. */}
      <span role="tooltip"
        className={clsx(
          'pointer-events-none absolute z-50 hidden w-max max-w-[280px] animate-fade-in rounded-lg bg-slate-900 px-3 py-2 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-slate-100 shadow-pop',
          'group-hover/tip:block group-focus-within/tip:block',
          side === 'bottom' ? 'top-full mt-2' : 'bottom-full mb-2',
          { center: 'left-1/2 -translate-x-1/2', start: '-left-2', end: '-right-2' }[align],
        )}>
        {children}
      </span>
    </span>
  )
}

export type MenuItem = { label: ReactNode; onClick: () => void; icon?: ReactNode; danger?: boolean; hidden?: boolean }
/** Dropdown cho các thao tác ít dùng. */
export function Menu({ items, label = 'Thêm thao tác', align = 'right', trigger }: { items: MenuItem[]; label?: string; align?: 'left' | 'right'; trigger?: ReactNode }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])
  const visible = items.filter((i) => !i.hidden)
  if (!visible.length) return null
  return (
    <div ref={ref} className="relative inline-flex">
      {trigger ? <span onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((v) => !v) }}>{trigger}</span> : (
        <Button variant="ghost" size="icon" aria-label={label} aria-expanded={open}
          onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((v) => !v) }}>
          <MoreHorizontal className="h-4 w-4" />
        </Button>
      )}
      {open && (
        <div role="menu" className={clsx('absolute top-full z-40 mt-1 min-w-[180px] animate-fade-in rounded-lg border border-slate-200 bg-white p-1 shadow-pop', align === 'right' ? 'right-0' : 'left-0')}>
          {visible.map((it, i) => (
            <button key={i} role="menuitem"
              onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen(false); it.onClick() }}
              className={clsx('flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] transition-colors',
                it.danger ? 'text-rose-600 hover:bg-rose-50' : 'text-slate-700 hover:bg-slate-100')}>
              {it.icon && <span className="text-slate-400 [&>svg]:h-4 [&>svg]:w-4">{it.icon}</span>}{it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/* ───────────────────────── Badges ───────────────────────── */

const BADGE = {
  slate: 'bg-slate-100 text-slate-700',
  brand: 'bg-brand-50 text-brand-700',
  green: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  rose: 'bg-rose-50 text-rose-700',
  violet: 'bg-violet-50 text-violet-700',
  cyan: 'bg-sky-50 text-sky-700',
}
export function Badge({ color = 'slate', children, className }: { color?: keyof typeof BADGE; children: ReactNode; className?: string }) {
  return <span className={clsx('inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-full px-2.5 text-xs font-medium [&>svg]:h-3 [&>svg]:w-3', BADGE[color], className)}>{children}</span>
}

/** Dấu chấm trạng thái + nhãn – nhẹ hơn badge, dùng trong bảng. */
export function StatusDot({ tone, children }: { tone: 'green' | 'amber' | 'rose' | 'brand' | 'slate'; children: ReactNode }) {
  const c = { green: 'bg-emerald-500', amber: 'bg-amber-500', rose: 'bg-rose-500', brand: 'bg-brand-500', slate: 'bg-slate-300' }[tone]
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-[13px] text-slate-700"><span className={clsx('h-1.5 w-1.5 rounded-full', c)} />{children}</span>
}

export const LEVEL_LABEL: Record<string, string> = { BEGINNER: 'Beginner', INTERMEDIATE: 'Intermediate', ADVANCED: 'Advanced', MIXED: 'Mixed' }
/** Cấp độ: thanh tín hiệu 1–3 + nhãn, trung tính – tránh dùng nhiều màu. */
export function LevelBadge({ level }: { level: string | null }) {
  if (!level) return null
  const n = ({ BEGINNER: 1, INTERMEDIATE: 2, ADVANCED: 3 } as Record<string, number>)[level] ?? 0
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium text-slate-500" title={`Level: ${LEVEL_LABEL[level] ?? level}`}>
      <span className="flex items-end gap-[2px]" aria-hidden>
        {[1, 2, 3].map((i) => <span key={i} className={clsx('w-[3px] rounded-[1px]', n === 0 ? 'bg-slate-400' : i <= n ? 'bg-slate-600' : 'bg-slate-200')} style={{ height: 4 + i * 2 }} />)}
      </span>
      {LEVEL_LABEL[level] ?? level}
    </span>
  )
}

/* ───────────────────────── States ───────────────────────── */

export function Spinner({ label, className }: { label?: string; className?: string }) {
  return (
    <div className={clsx('flex items-center justify-center gap-2.5 py-12 text-sm text-slate-400', className)}>
      <Loader2 className="h-4 w-4 animate-spin" />{label}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-lg bg-slate-100', className)} />
}

export function CardSkeletonGrid({ n = 6 }: { n?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {Array.from({ length: n }).map((_, i) => (
        <Card key={i} className="space-y-3 p-5">
          <Skeleton className="h-3 w-1/3" /><Skeleton className="h-4 w-4/5" /><Skeleton className="h-4 w-3/5" /><Skeleton className="mt-6 h-3 w-1/2" />
        </Card>
      ))}
    </div>
  )
}

export function ListSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={clsx('space-y-4 p-5', className)}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-3"><Skeleton className="h-8 w-8 rounded-full" /><div className="flex-1 space-y-2"><Skeleton className="h-3 w-2/3" /><Skeleton className="h-3 w-1/3" /></div></div>
      ))}
    </div>
  )
}

export function EmptyState({ title, description, action, icon, className }: { title: string; description?: ReactNode; action?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <div className={clsx('flex flex-col items-center justify-center px-6 py-12 text-center', className)}>
      <div className="mb-3 text-slate-300 [&>svg]:h-6 [&>svg]:w-6">{icon ?? <Inbox />}</div>
      <p className="text-sm font-medium text-slate-700">{title}</p>
      {description && <p className="mt-1 max-w-sm text-[13px] text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const e = toApiError(error)
  return (
    <div className="flex flex-col items-center justify-center px-6 py-10 text-center">
      <AlertTriangle className="mb-3 h-5 w-5 text-rose-500" />
      <p className="text-sm font-medium text-slate-800">Couldn’t load data</p>
      <p className="mt-1 max-w-md text-[13px] text-slate-500">{e.message}</p>
      {e.code !== 'http_error' && <p className="mt-1 font-mono text-2xs text-slate-400">{e.code}</p>}
      {onRetry && <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}><RefreshCw className="h-3.5 w-3.5" />Retry</Button>}
    </div>
  )
}

/* ───────────────────────── Navigation ───────────────────────── */

export function Pagination({ page, pages, onChange }: { page: number; pages: number; onChange: (p: number) => void }) {
  if (pages <= 1) return null
  const nums = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1)
  return (
    <nav className="flex items-center justify-center gap-1 pt-6" aria-label="Pagination">
      <Button variant="ghost" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => onChange(page - 1)}><ChevronLeft className="h-4 w-4" /></Button>
      {nums.map((n, i) => (
        <span key={n} className="flex items-center">
          {i > 0 && n - nums[i - 1] > 1 && <span className="px-1 text-slate-300">…</span>}
          <button onClick={() => onChange(n)} aria-current={n === page ? 'page' : undefined}
            className={clsx('h-8 min-w-8 rounded-lg px-2 text-[13px] tnum transition-colors', n === page ? 'bg-brand-600 font-semibold text-white' : 'text-slate-600 hover:bg-slate-100')}>{n}</button>
        </span>
      ))}
      <Button variant="ghost" size="icon" aria-label="Next page" disabled={page >= pages} onClick={() => onChange(page + 1)}><ChevronRight className="h-4 w-4" /></Button>
    </nav>
  )
}

export function Tabs<T extends string>({ value, onChange, items, className }: { value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode }[]; className?: string }) {
  return (
    <div role="tablist" className={clsx('inline-flex max-w-full overflow-x-auto rounded-lg bg-slate-100 p-0.5 scrollbar-none', className)}>
      {items.map((it) => (
        <button key={it.value} role="tab" aria-selected={value === it.value} onClick={() => onChange(it.value)}
          className={clsx('inline-flex h-7 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-3 text-[13px] font-medium transition-colors [&>svg]:h-3.5 [&>svg]:w-3.5',
            value === it.value ? 'bg-white text-brand-700 shadow-card ring-1 ring-slate-200/60' : 'text-slate-500 hover:text-slate-800')}>
          {it.label}
        </button>
      ))}
    </div>
  )
}

/** Tab gạch chân – dùng trong header của Card. */
export function UnderlineTabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode; count?: number }[] }) {
  return (
    <div role="tablist" className="-mb-px flex gap-5 overflow-x-auto scrollbar-none">
      {items.map((it) => (
        <button key={it.value} role="tab" aria-selected={value === it.value} onClick={() => onChange(it.value)}
          className={clsx('flex h-[52px] shrink-0 items-center gap-1.5 border-b-[3px] text-[13px] font-semibold transition-colors',
            value === it.value ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-800')}>
          {it.label}{it.count != null && <span className="tnum text-slate-400">{it.count}</span>}
        </button>
      ))}
    </div>
  )
}

/* ───────────────────────── Data display ───────────────────────── */

/** KPI: số lớn + nhãn ngắn + một thông tin phụ. */
const STAT_TONE = {
  brand: 'bg-brand-50 text-brand-600', green: 'bg-emerald-50 text-emerald-600', amber: 'bg-amber-50 text-amber-600',
  violet: 'bg-violet-50 text-violet-600', rose: 'bg-rose-50 text-rose-600', cyan: 'bg-sky-50 text-sky-600',
}
export type StatTone = keyof typeof STAT_TONE
export function Stat({ label, value, hint, info, icon, tone = 'brand' }: { label: string; value: ReactNode; hint?: ReactNode; info?: ReactNode; icon?: ReactNode; tone?: StatTone }) {
  return (
    <div className="flex min-w-0 items-center gap-3.5 px-5 py-4">
      {icon && <span className={clsx('flex h-11 w-11 shrink-0 items-center justify-center rounded-xl [&>svg]:h-5 [&>svg]:w-5', STAT_TONE[tone])}>{icon}</span>}
      <div className="min-w-0">
        <p className="flex items-center gap-1.5 text-[13px] text-slate-500">{label}{info && <InfoTip>{info}</InfoTip>}</p>
        <p className="mt-0.5 text-[24px] font-bold leading-tight tracking-tight tnum text-ink">{value}</p>
        {hint && <p className="mt-0.5 truncate text-xs text-slate-400">{hint}</p>}
      </div>
    </div>
  )
}

/** Hàng KPI liền khối, phân tách bằng đường mảnh – gọn hơn nhiều card rời. */
export function StatGroup({ children, className, cols = 4 }: { children: ReactNode; className?: string; cols?: 3 | 4 }) {
  return (
    <div className={clsx('grid gap-px overflow-hidden rounded-xl border border-slate-200/80 bg-slate-100 shadow-card [&>*]:bg-white', cols === 4 ? 'grid-cols-2 lg:grid-cols-4' : 'grid-cols-1 sm:grid-cols-3', className)}>
      {children}
    </div>
  )
}

/** Tiêu đề trang gọn: icon nhỏ màu nhạt + tiêu đề, nền trong suốt – không chiếm chỗ nội dung. */
export function PageHeader({ title, description, action, icon, children, className }: { title: ReactNode; description?: ReactNode; action?: ReactNode; icon?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div className={clsx('mb-6', className)}>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          {icon && <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 [&>svg]:h-[18px] [&>svg]:w-[18px]">{icon}</span>}
          <div className="min-w-0">
            <h1 className="text-[22px] font-bold leading-tight tracking-tight text-ink">{title}</h1>
            {description && <p className="mt-0.5 text-[13px] text-slate-500">{description}</p>}
          </div>
        </div>
        {action && <div className="flex flex-wrap items-center gap-2">{action}</div>}
      </div>
      {children && <div className="mt-4">{children}</div>}
    </div>
  )
}

/** `group`: control không phải ô nhập đơn (vd. Segmented) → bọc bằng div để bấm nhãn không kích hoạt nút đầu tiên. */
export function Field({ label, hint, error, children, required, info, group }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; required?: boolean; info?: ReactNode; group?: boolean }) {
  const Tag = group ? 'div' : 'label'
  return (
    <Tag className="block">
      <span className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-slate-700">
        {label}{required && <span className="text-rose-500">*</span>}{info && <InfoTip>{info}</InfoTip>}
      </span>
      {children}
      {error ? <span className="mt-1.5 block text-xs text-rose-600">{error}</span> : hint && <span className="mt-1.5 block text-xs text-slate-400">{hint}</span>}
    </Tag>
  )
}

export const inputCls = 'w-full rounded-lg border border-slate-200 bg-white px-3 py-[7px] text-sm text-slate-900 placeholder:text-slate-400 transition-colors hover:border-slate-300 focus:border-brand-500 focus:outline-none focus:ring-[3px] focus:ring-brand-500/15 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500'
export const selectCls = clsx(inputCls, 'cursor-pointer pr-8')
export const textareaCls = clsx(inputCls, 'min-h-[88px] resize-y leading-relaxed')

/* ───────────────────────── Drawer (slide-over) ───────────────────────── */

/** Khung trượt từ phải cho form tạo mới: tiêu đề + mô tả, thân cuộn được, chân cố định (nút hành động). Esc / bấm nền để
 *  đóng (trừ khi `busy`); khóa cuộn trang khi mở. */
export function Drawer({ open, onClose, title, description, info, icon, children, footer, width = 'max-w-xl', busy }: {
  open: boolean; onClose: () => void; title: ReactNode; description?: ReactNode; info?: ReactNode; icon?: ReactNode; children: ReactNode
  footer?: ReactNode; width?: string; busy?: boolean
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !busy) onClose() }
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev }
  }, [open, busy, onClose])
  if (!open) return null
  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true">
      <div className="absolute inset-0 animate-fade-in bg-slate-900/30 backdrop-blur-[2px]" onClick={() => !busy && onClose()} />
      <div className={clsx('relative flex h-full w-full animate-slide-in flex-col bg-white shadow-lift', width)}>
        <div className="flex items-start gap-3 border-b border-slate-200/80 px-6 py-5">
          {icon && <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 [&>svg]:h-[18px] [&>svg]:w-[18px]">{icon}</span>}
          <div className="min-w-0 flex-1 self-center">
            <h2 className="flex items-center gap-2 text-[18px] font-bold leading-tight text-ink">{title}{info && <InfoTip align="start">{info}</InfoTip>}</h2>
            {description && <p className="mt-1 text-[13px] text-slate-500">{description}</p>}
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close" className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"><X className="h-4 w-4" /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
        {footer && <div className="flex items-center justify-end gap-2 border-t border-slate-200/80 bg-slate-50/70 px-6 py-3.5">{footer}</div>}
      </div>
    </div>,
    document.body,
  )
}

/** Nhóm trường trong form dài: tiêu đề nhỏ + mô tả + lưới trường. */
export function FormSection({ title, description, info, children, className }: { title: string; description?: ReactNode; info?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={clsx('border-b border-slate-100 pb-6 pt-1 last:border-0 last:pb-0 [&+&]:pt-6', className)}>
      <h3 className="flex items-center gap-1.5 text-[13px] font-semibold uppercase tracking-wide text-slate-500">{title}{info && <InfoTip align="start">{info}</InfoTip>}</h3>
      {description && <p className="mt-1 text-xs text-slate-400">{description}</p>}
      <div className="mt-4 grid gap-4">{children}</div>
    </section>
  )
}

/** Nút chọn dạng phân đoạn (ít lựa chọn, ví dụ quyền / cấp độ). */
export function Segmented<T extends string>({ value, onChange, items, className }: { value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode; icon?: ReactNode }[]; className?: string }) {
  return (
    <div className={clsx('inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5', className)} role="radiogroup">
      {items.map((it) => (
        <button key={it.value} type="button" role="radio" aria-checked={value === it.value} onClick={() => onChange(it.value)}
          className={clsx('inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors [&>svg]:h-3.5 [&>svg]:w-3.5',
            value === it.value ? 'bg-white text-slate-900 shadow-card ring-1 ring-slate-200' : 'text-slate-500 hover:text-slate-800')}>
          {it.icon}{it.label}
        </button>
      ))}
    </div>
  )
}

/** Thanh giá trị ngang mảnh (dùng cho score/similarity trong danh sách). */
export function MeterBar({ value, max, className, color = 'bg-slate-800' }: { value: number; max: number; className?: string; color?: string }) {
  return <div className={clsx('h-1 rounded-full bg-slate-100', className)}><div className={clsx('h-1 rounded-full', color)} style={{ width: `${Math.max(2, Math.min(100, (value / (max || 1)) * 100))}%` }} /></div>
}

/** Cặp nhãn / giá trị nhỏ. */
export function KV({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <p className="text-xs text-slate-400">{k}</p>
      <p className={clsx('mt-0.5 truncate text-sm font-medium text-slate-800', mono && 'font-mono text-[13px] tnum')}>{v}</p>
    </div>
  )
}

export const fmt = {
  num: (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString('vi-VN')),
  compact: (n: number | null | undefined) => (n == null ? '—' : Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(n)),
  dec: (n: number | null | undefined, d = 3) => (n == null ? '—' : n.toFixed(d)),
  date: (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString('vi-VN') : '—'),
  datetime: (s: string | null | undefined) => (s ? new Date(s.endsWith('Z') || s.includes('+') ? s : s + 'Z').toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' }) : '—'),
  hours: (h: number | null | undefined) => (h == null ? '—' : `${Math.round(h)}h`),
  /** Tên gọi: từ cuối của họ tên tiếng Việt; tên dạng “Người học #123” thì giữ nguyên. */
  givenName: (full: string | null | undefined) => {
    const parts = (full ?? '').trim().split(/\s+/).filter(Boolean)
    const last = parts[parts.length - 1]
    if (!last) return ''
    return /^[#\d]/.test(last) ? parts.join(' ') : last
  },
  /** Chữ cái đại diện cho avatar – bỏ qua ký tự không phải chữ (#, số). */
  initial: (full: string | null | undefined) => {
    const parts = (full ?? '').trim().split(/\s+/).filter((w) => /^\p{L}/u.test(w))
    return (parts[parts.length - 1]?.[0] ?? '?').toUpperCase()
  },
}
