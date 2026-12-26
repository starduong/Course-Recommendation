import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Compass, Search, SlidersHorizontal, X } from 'lucide-react'
import type { Facet, SubdomainFacet } from '@/types'
import { domainTheme } from '@/components/visual'
import { api } from '@/api/endpoints'
import { CourseCard } from '@/components/CourseCard'
import { Button, CardSkeletonGrid, EmptyState, ErrorState, LEVEL_LABEL, PageHeader, Pagination, clsx, inputCls, selectCls } from '@/components/ui'

const SORTS = [['popular', 'Most popular'], ['rating', 'Top rated'], ['enrollment', 'Most enrolled'], ['duration_asc', 'Shortest'], ['title', 'Title A→Z']]
// thứ tự = phân cấp: lĩnh vực › lĩnh vực con › chuyên ngành, rồi các bộ lọc khác (series: link cũ, vẫn lọc được)
const FILTERS: [string, string][] = [['domain', 'Domain'], ['subdomain', 'Subdomain'], ['specialization', 'Specialization'], ['series', 'Series'], ['level', 'Level'], ['skill', 'Skill'], ['q', 'Search']]

export default function Courses() {
  const [sp, setSp] = useSearchParams()
  const p = Object.fromEntries(sp.entries())
  const page = Number(p.page ?? 1)
  const [q, setQ] = useState(p.q ?? '')
  const [showFilters, setShowFilters] = useState(false)
  useEffect(() => setQ(p.q ?? ''), [p.q])
  const upd = (patch: Record<string, string | undefined>) => {
    const n: Record<string, string | undefined> = { ...p, ...patch, page: patch.page ?? '1' }
    Object.keys(n).forEach((k) => (n[k] === undefined || n[k] === '') && delete n[k])
    setSp(n as Record<string, string>)
  }
  const facets = useQuery({ queryKey: ['facets'], queryFn: api.facets, staleTime: 600_000 })
  const list = useQuery({ queryKey: ['courses', p], queryFn: () => api.courses({ ...p, page, page_size: 12 }), placeholderData: keepPreviousData })
  const active = FILTERS.filter(([k]) => p[k])
  const subs = facets.data?.subdomains ?? []
  const specs = facets.data?.specializations ?? []
  const parentOf = (s?: string) => subs.find((x) => x.value === s)?.domain ?? undefined
  // đổi lĩnh vực → bỏ lĩnh vực con / chuyên ngành không thuộc lĩnh vực mới; bỏ lĩnh vực → bỏ luôn lĩnh vực con của nó
  const pickDomain = (d?: string) => upd({
    domain: d,
    subdomain: d && parentOf(p.subdomain) === d ? p.subdomain : undefined,
    specialization: !d || specs.find((x) => x.value === p.specialization)?.domains.includes(d) ? p.specialization : undefined,
  })
  // chọn lĩnh vực con → bật luôn lĩnh vực cha (mọi khóa của lĩnh vực con đều thuộc lĩnh vực cha nên kết quả không đổi)
  const pickSub = (s?: string) => upd({ subdomain: s, domain: s ? parentOf(s) ?? p.domain : p.domain })
  const subItems = p.domain ? subs.filter((x) => x.domain === p.domain) : subs
  const specItems = p.domain ? specs.filter((x) => x.domains.includes(p.domain)) : specs

  return (
    <div>
      <PageHeader title="Explore courses" icon={<Compass />}>
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1 scrollbar-none">
          {facets.data?.domains.map((d) => (
            <button key={d.value} onClick={() => pickDomain(p.domain === d.value ? undefined : d.value)} aria-pressed={p.domain === d.value}
              className={clsx("inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold transition-colors",
                p.domain === d.value ? "bg-brand-600 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-brand-50 hover:text-brand-700 hover:ring-brand-200")}>
              <DomainIcon domain={d.value} />{d.value}<span className="tnum opacity-60">{d.count}</span>
            </button>
          ))}
        </div>
      </PageHeader>
      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <div className="lg:hidden">
          <Button variant="outline" size="sm" onClick={() => setShowFilters(!showFilters)}><SlidersHorizontal className="h-3.5 w-3.5" />Filters{active.length > 0 && <span className="tnum text-slate-400">{active.length}</span>}</Button>
        </div>
        <aside className={clsx('overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card lg:sticky lg:top-[132px] lg:block lg:self-start', !showFilters && 'hidden')}>
          <div className="flex h-[52px] items-center justify-between border-b border-slate-100 px-5">
            <h3 className="flex items-center gap-2 text-[15px] font-bold text-ink"><SlidersHorizontal className="h-4 w-4 text-brand-600" />Filters</h3>
            {active.length > 0 && <button onClick={() => setSp({})} className="text-xs font-semibold text-brand-700 hover:underline">Reset</button>}
          </div>
          <div className="space-y-5 p-5">
          <form onSubmit={(e) => { e.preventDefault(); upd({ q }) }} className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className={clsx(inputCls, 'pl-9')} placeholder="Title, skill, partner…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter by keyword" />
          </form>
          <div className="space-y-4 rounded-lg bg-slate-50 p-3 ring-1 ring-slate-100">
            <p className="text-2xs font-semibold uppercase tracking-wider text-slate-500">Classification</p>
            <FacetSelect label="Subdomain" hint={p.domain ? `in ${p.domain}` : 'grouped by domain'} value={p.subdomain} items={subItems} groupBy={p.domain ? undefined : facets.data?.domains} onChange={pickSub} />
            <FacetSelect label="Specialization" hint={p.domain ? `in ${p.domain}` : undefined} value={p.specialization} items={specItems} onChange={(v) => upd({ specialization: v })} />
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold text-slate-600">Level</p>
            <div className="flex flex-wrap gap-1.5">
              {facets.data?.levels.map((l) => (
                <button key={l.value} onClick={() => upd({ level: p.level === l.value ? undefined : l.value })} aria-pressed={p.level === l.value}
                  className={clsx('inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium transition-colors',
                    p.level === l.value ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 bg-white text-slate-600 hover:border-brand-300 hover:text-brand-700')}>
                  {LEVEL_LABEL[l.value] ?? l.value}<span className="tnum opacity-50">{l.count}</span>
                </button>
              ))}
            </div>
          </div>
          <FacetSelect label="Skills Acquired" value={p.skill} items={facets.data?.skills} onChange={(v) => upd({ skill: v })} />
          </div>
        </aside>

        <div className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5 shadow-card">
            <div className="flex min-h-8 flex-wrap items-center gap-1.5">
              <span className="mr-2 text-sm text-slate-600"><b className="font-bold tnum text-ink">{list.data ? list.data.total.toLocaleString() : '…'}</b> courses</span>
              {list.data?.corrected_q && <span className="mr-2 text-xs text-slate-500">Showing results for <b className="font-semibold text-ink">“{list.data.corrected_q}”</b></span>}
              {active.map(([k, label]) => (
                <button key={k} onClick={() => (k === 'domain' ? pickDomain(undefined) : upd({ [k]: undefined }))} title={`Remove ${label.toLowerCase()} filter`}
                  className="inline-flex h-7 items-center gap-1 rounded-full bg-brand-50 pl-2.5 pr-1.5 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100">
                  <span className="font-medium text-brand-500">{label}:</span>{k === 'level' ? LEVEL_LABEL[p[k]] : p[k]}<X className="h-3 w-3 text-brand-400" />
                </button>
              ))}
              {active.length > 1 && <button onClick={() => setSp({})} className="px-1.5 text-xs font-medium text-slate-500 hover:text-slate-900">Clear all</button>}
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-500">Sort by<select className={clsx(selectCls, '!h-8 !w-auto !py-0 text-[13px]')} value={p.sort ?? 'popular'} onChange={(e) => upd({ sort: e.target.value })} aria-label="Sort">
              {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select></label>
          </div>
          {list.isLoading ? <CardSkeletonGrid /> : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> :
            list.data!.items.length === 0 ? <EmptyState title="No matching courses" description="Remove some filters or try another keyword." action={<Button variant="outline" size="sm" onClick={() => setSp({})}>Clear filters</Button>} /> : (
              <div className={clsx('grid gap-5 transition-opacity sm:grid-cols-2 lg:grid-cols-3', list.isFetching && 'opacity-60')}>
                {list.data!.items.map((c) => <CourseCard key={c.id} course={c} />)}
              </div>
            )}
          {list.data && <Pagination page={page} pages={list.data.pages} onChange={(n) => { upd({ page: String(n) }); window.scrollTo({ top: 0 }) }} />}
        </div>
      </div>
    </div>
  )
}

/** Ô chọn một giá trị lọc; `groupBy` = danh sách lĩnh vực → nhóm lĩnh vực con theo lĩnh vực cha (optgroup). */
function FacetSelect({ label, hint, value, items, groupBy, onChange }: { label: string; hint?: string; value?: string; items?: Facet[]; groupBy?: Facet[]; onChange: (v?: string) => void }) {
  const opt = (i: Facet) => <option key={i.value} value={i.value}>{i.value} ({i.count})</option>
  return (
    <label className="block">
      <span className="mb-2 flex items-baseline justify-between gap-2 text-xs font-semibold text-slate-600">{label}{hint && <span className="truncate text-2xs font-normal text-slate-400">{hint}</span>}</span>
      <select className={selectCls} value={value ?? ''} onChange={(e) => onChange(e.target.value || undefined)}>
        <option value="">All</option>
        {groupBy
          ? groupBy.map((g) => {
              const kids = (items as SubdomainFacet[] | undefined)?.filter((i) => i.domain === g.value) ?? []
              return kids.length > 0 && <optgroup key={g.value} label={g.value}>{kids.map(opt)}</optgroup>
            })
          : items?.map(opt)}
      </select>
    </label>
  )
}

function DomainIcon({ domain }: { domain: string }) {
  const I = domainTheme(domain).icon
  return <I className="h-4 w-4" />
}
