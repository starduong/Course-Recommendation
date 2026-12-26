import { Fragment, useMemo } from 'react'
import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, GraduationCap } from 'lucide-react'
import { api } from '@/api/endpoints'
import { domainTheme } from './visual'
import { clsx } from './ui'

/**
 * Phân loại khóa học theo 3 cấp, hiển thị cùng nhau ở đầu thẻ / trang chi tiết:
 *   Domain (lĩnh vực) › Subdomain (lĩnh vực con)  ·  Specialization (chuyên ngành = chương trình / chứng chỉ chứa khóa).
 * Dữ liệu lưu domain / subdomain dạng "A; B" và KHÔNG ghép theo vị trí, nên lĩnh vực con được nhóm dưới lĩnh vực cha
 * lấy từ /api/courses/facets (course_service.subdomain_parents).
 */
export type DomainGroup = { domain: string; subdomains: string[] }

const split = (s: string | null | undefined) => (s ?? '').split(';').map((x) => x.trim()).filter(Boolean)

/** Lĩnh vực con → lĩnh vực cha (facets dùng chung cache với trang Courses). */
export function useSubdomainParents(): Record<string, string> {
  const facets = useQuery({ queryKey: ['facets'], queryFn: api.facets, staleTime: 600_000 })
  return useMemo(() => Object.fromEntries((facets.data?.subdomains ?? []).map((s) => [s.value, s.domain ?? ''])), [facets.data])
}

export function groupTaxonomy(domain: string | null, subdomain: string | null, parents: Record<string, string>): DomainGroup[] {
  const ds = split(domain)
  const ss = split(subdomain)
  // chưa có bản đồ cha (facets đang tải) → không đoán cặp, gộp tất cả thành một dòng
  if (ds.length > 1 && !ss.every((s) => ds.includes(parents[s]))) return [{ domain: ds.join(' · '), subdomains: ss }]
  return ds.map((d) => ({ domain: d, subdomains: ds.length === 1 ? ss : ss.filter((s) => parents[s] === d) }))
}

type Props = { domain: string | null; subdomain: string | null; specialization: string | null }

/** Bản gọn cho thẻ khóa học (không có link – cả thẻ đã là link): mỗi lĩnh vực một dòng "lĩnh vực › lĩnh vực con",
 *  rồi một dòng chuyên ngành. Giữ chỗ 3 dòng (tối đa 2 lĩnh vực) để tên khóa thẳng hàng giữa các thẻ. */
export function TaxonomyLines({ domain, subdomain, specialization }: Props) {
  const groups = groupTaxonomy(domain, subdomain, useSubdomainParents())
  return (
    <div className="min-h-[52px] space-y-0.5 text-xs leading-4">
      {groups.map((g) => (
        <p key={g.domain} className="truncate" title={[g.domain, g.subdomains.join(', ')].filter(Boolean).join(' › ')}>
          <span className="font-semibold" style={{ color: domainTheme(g.domain).text }}>{g.domain}</span>
          {g.subdomains.length > 0 && <><ChevronRight className="mx-0.5 inline h-3 w-3 -translate-y-px text-slate-400" /><span className="text-slate-600">{g.subdomains.join(', ')}</span></>}
        </p>
      ))}
      <p className={clsx('flex min-w-0 items-center gap-1.5', specialization ? 'text-slate-600' : 'text-slate-400')} title={specialization ?? undefined}>
        <GraduationCap className="h-3.5 w-3.5 shrink-0 text-slate-400" />
        <span className="truncate">{specialization ?? 'Standalone course'}</span>
      </p>
    </div>
  )
}

const LABEL = 'text-2xs font-semibold uppercase tracking-wider text-slate-500'

/** Bản đầy đủ cho đầu trang chi tiết: bảng 3 cột Domain | Subdomain | Specialization, mỗi giá trị lọc được trang Courses. */
export function TaxonomyPanel({ domain, subdomain, specialization, seriesPos }: Props & { seriesPos?: string | null }) {
  const groups = groupTaxonomy(domain, subdomain, useSubdomainParents())
  if (!groups.length && !specialization) return null
  const spec = specialization
    ? <div className="min-w-0">
        <Link to={`/courses?specialization=${encodeURIComponent(specialization)}`} className="inline-flex max-w-full items-start gap-1.5 text-[13px] font-semibold text-ink hover:text-brand-700 hover:underline">
          <GraduationCap className="mt-px h-4 w-4 shrink-0 text-brand-600" /><span>{specialization}</span>
        </Link>
        {seriesPos && <p className="mt-0.5 pl-[22px] text-xs text-slate-500">{seriesPos}</p>}
      </div>
    : <p className="flex items-center gap-1.5 text-[13px] text-slate-400"><GraduationCap className="h-4 w-4" />Standalone course</p>

  return (
    <section aria-label="Course classification" className="rounded-xl bg-white/80 px-4 py-3 ring-1 ring-slate-200/80 backdrop-blur-sm">
      <div className="grid gap-x-6 gap-y-2 sm:grid-cols-[minmax(0,auto)_minmax(0,1fr)_minmax(0,1fr)]">
        <p className={clsx(LABEL, 'hidden sm:block')}>Domain</p>
        <p className={clsx(LABEL, 'hidden sm:block')}>Subdomain</p>
        <p className={clsx(LABEL, 'hidden sm:block')}>Specialization</p>
        <p className={clsx(LABEL, 'sm:hidden')}>Domain › Subdomain</p>
        {groups.map((g, i) => (
          // mỗi lĩnh vực một hàng; lĩnh vực con nằm cùng hàng với lĩnh vực cha
          <Fragment key={g.domain}>
            <div className="flex min-w-0 flex-wrap items-center gap-x-1 sm:block sm:[grid-column:1] sm:[grid-row:var(--r)]" style={{ '--r': i + 2 } as CSSProperties}>
              <DomainLink domain={g.domain} />
              {g.subdomains.length > 0 && <ChevronRight className="mx-1 inline h-3.5 w-3.5 text-slate-400 sm:hidden" />}
              <span className="sm:hidden"><SubLinks items={g.subdomains} /></span>
            </div>
            <div className="hidden min-w-0 self-center sm:block sm:[grid-column:2] sm:[grid-row:var(--r)]" style={{ '--r': i + 2 } as CSSProperties}>
              <SubLinks items={g.subdomains} />
            </div>
          </Fragment>
        ))}
        <p className={clsx(LABEL, 'mt-1 sm:hidden')}>Specialization</p>
        <div className="min-w-0 sm:[grid-column:3] sm:[grid-row:2/span_var(--n)]" style={{ '--n': Math.max(1, groups.length) } as CSSProperties}>{spec}</div>
      </div>
    </section>
  )
}

function DomainLink({ domain }: { domain: string }) {
  const t = domainTheme(domain)
  const I = t.icon
  return (
    <Link to={`/courses?domain=${encodeURIComponent(domain)}`} style={{ background: t.soft, color: t.text }}
      className="inline-flex h-7 max-w-full items-center gap-1.5 rounded-full px-2.5 text-[13px] font-semibold transition-opacity hover:opacity-80">
      <I className="h-3.5 w-3.5 shrink-0" /><span className="truncate">{domain}</span>
    </Link>
  )
}

function SubLinks({ items }: { items: string[] }) {
  if (!items.length) return <span className="text-[13px] text-slate-400">—</span>
  return (
    <span className="text-[13px] leading-7 text-slate-700">
      {items.map((s, i) => (
        <Fragment key={s}>
          {i > 0 && <span className="text-slate-300">, </span>}
          <Link to={`/courses?subdomain=${encodeURIComponent(s)}`} className="font-medium hover:text-brand-700 hover:underline">{s}</Link>
        </Fragment>
      ))}
    </span>
  )
}
