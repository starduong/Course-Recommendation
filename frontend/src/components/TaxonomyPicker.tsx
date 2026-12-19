import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, Briefcase, Check, ChevronDown, Info, LayoutGrid, Loader2, Pencil, Search, Sparkles, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { clsx } from './ui'
import type { CipProgram, OnetOccupation, SocMajor, TaxonomyMatch } from '@/types'

/**
 * Ô chọn có ràng buộc danh mục (docs/TAXONOMY.md):
 * - Ngành học → 1 ngành CIP 2020; Mục tiêu nghề → 1 trong 1.016 nghề O*NET-SOC 2019 (duyệt theo 23 nhóm nghề SOC).
 * Người học gõ tự do để TÌM, nhưng chỉ lưu được giá trị đã CHỌN trong danh sách (máy chủ từ chối chữ ngoài danh mục).
 * Giao diện không hiển thị mã danh mục – chỉ tên ngành / nghề và nhóm của nó.
 */

export interface FieldValue { field: CipProgram; input: string | null; match: TaxonomyMatch | null }
export interface CareerValue { onet: OnetOccupation; major: SocMajor; input: string | null; match: TaxonomyMatch | null }

type Tone = 'brand' | 'violet'
const TONE: Record<Tone, { tile: string; ring: string; chip: string }> = {
  brand: { tile: 'bg-brand-50 text-brand-600', ring: 'focus-within:border-brand-500 focus-within:ring-brand-500/15', chip: 'hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700' },
  violet: { tile: 'bg-violet-50 text-violet-600', ring: 'focus-within:border-violet-500 focus-within:ring-violet-500/15', chip: 'hover:border-violet-300 hover:bg-violet-50 hover:text-violet-700' },
}

function useDebounced<T>(v: T, ms = 300) {
  const [d, setD] = useState(v)
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t) }, [v, ms])
  return d
}

/** Thẻ đã chọn: biểu tượng + tên + nhóm. */
function Selected({ icon, tone, title, group, onClear, onEdit }: {
  icon: ReactNode; tone: Tone; title: string; group: string; onClear: () => void; onEdit: () => void
}) {
  return (
    <div className="group rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm transition-shadow hover:shadow-md">
      <div className="flex items-start gap-3">
        <span className={clsx('flex h-10 w-10 shrink-0 items-center justify-center rounded-xl [&>svg]:h-5 [&>svg]:w-5', TONE[tone].tile)}>{icon}</span>
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-ink">
            <span className="truncate">{title}</span>
            <Check className="h-4 w-4 shrink-0 text-emerald-500" aria-label="Selected" />
          </p>
          <p className="mt-0.5 text-xs leading-snug text-slate-500">{group}</p>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          <button type="button" onClick={onEdit} aria-label="Change" title="Change" className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-ink"><Pencil className="h-4 w-4" /></button>
          <button type="button" onClick={onClear} aria-label="Remove" title="Remove" className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"><X className="h-4 w-4" /></button>
        </div>
      </div>
    </div>
  )
}

interface Opt { key: string; title: string; sub: ReactNode; via?: string | null; ai?: boolean; pick: () => void }

/** Ô tìm kiếm + danh sách gợi ý, điều khiển bằng bàn phím. */
function SearchBox({ placeholder, initial, loading, options, onQuery, onCancel, empty, icon, tone, children }: {
  placeholder: string; initial: string; loading: boolean; options: Opt[]; onQuery: (q: string) => void
  onCancel?: () => void; empty: ReactNode; icon: ReactNode; tone: Tone; children?: ReactNode
}) {
  const [q, setQ] = useState(initial)
  const [open, setOpen] = useState(!!initial)
  const [hi, setHi] = useState(0)
  const id = useId()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { onQuery(q) }, [q]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setHi(0), [options.length])
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', h); return () => document.removeEventListener('mousedown', h)
  }, [])
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setHi((h) => Math.min(h + 1, options.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); options[hi]?.pick() }
    else if (e.key === 'Escape') { setOpen(false); onCancel?.() }
  }
  return (
    <div ref={box} className="relative">
      <div className={clsx('flex h-11 items-center gap-2.5 rounded-xl border border-slate-200 bg-white px-3.5 shadow-sm transition-all hover:border-slate-300 focus-within:ring-[3px]', TONE[tone].ring)}>
        <span className="shrink-0 text-slate-400 [&>svg]:h-[18px] [&>svg]:w-[18px]">{icon}</span>
        <input className="h-full min-w-0 flex-1 bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none" value={q} placeholder={placeholder}
          role="combobox" aria-expanded={open} aria-controls={id} autoComplete="off"
          onChange={(e) => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
        {loading ? <Loader2 className="h-4 w-4 shrink-0 animate-spin text-slate-400" />
          : q ? <button type="button" aria-label="Clear search" onClick={() => setQ('')} className="shrink-0 rounded-md p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"><X className="h-4 w-4" /></button>
            : <Search className="h-4 w-4 shrink-0 text-slate-300" />}
      </div>
      {open && q.trim() && (
        <div id={id} role="listbox" className="absolute z-30 mt-1.5 max-h-[340px] w-full overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl">
          {options.length === 0 && !loading && <div className="px-3 py-4 text-center text-[13px] text-slate-500">{empty}</div>}
          {options.map((o, i) => (
            <button type="button" key={o.key} role="option" aria-selected={i === hi} onMouseEnter={() => setHi(i)} onMouseDown={(e) => e.preventDefault()} onClick={o.pick}
              className={clsx('flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors', i === hi ? 'bg-slate-100' : 'hover:bg-slate-50')}>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-medium text-slate-800">{o.title}</span>
                <span className="block truncate text-xs text-slate-400">{o.via ? <>Matched “{o.via}” · </> : null}{o.sub}</span>
              </span>
              {o.ai && <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-violet-50 px-2 py-0.5 text-2xs font-medium text-violet-600"><Sparkles className="h-3 w-3" />Similar</span>}
            </button>
          ))}
        </div>
      )}
      {children}
      {!open && q.trim() && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-700">
          <Info className="h-3.5 w-3.5 shrink-0" />Pick an option from the list — free text isn’t saved.
        </p>
      )}
    </div>
  )
}

/** Gợi ý phổ biến (chip) + nút mở danh mục theo nhóm. */
function Quick({ items, tone, browse, onBrowse, label }: {
  items: { key: string; title: string; pick: () => void }[]; tone: Tone; browse: boolean; onBrowse: () => void; label: string
}) {
  return (
    <div className="mt-2.5 space-y-2">
      {items.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-0.5 text-2xs font-semibold uppercase tracking-wide text-slate-400">Popular</span>
          {items.map((p) => (
            <button type="button" key={p.key} onClick={p.pick}
              className={clsx('max-w-full truncate rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 transition-colors', TONE[tone].chip)}>{p.title}</button>
          ))}
        </div>
      )}
      <button type="button" onClick={onBrowse} aria-expanded={browse}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 transition-colors hover:text-ink">
        <LayoutGrid className="h-3.5 w-3.5" />{label}<ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', browse && 'rotate-180')} />
      </button>
    </div>
  )
}

/** Duyệt danh mục: chọn nhóm (dạng chip cuộn được) → danh sách mục trong nhóm. */
function Browser<G extends { key: string; title: string }, I extends { key: string; title: string; group?: string }>({
  groups, group, onGroup, items, loading, onPick, tone,
}: { groups: G[]; group: string; onGroup: (k: string) => void; items: I[]; loading: boolean; onPick: (i: I) => void; tone: Tone }) {
  const [filter, setFilter] = useState('')
  const shown = filter.trim() ? items.filter((i) => i.title.toLowerCase().includes(filter.trim().toLowerCase())) : items
  let lastGroup = ''
  return (
    <div className="mt-2.5 overflow-hidden rounded-xl border border-slate-200 bg-slate-50/60">
      <ol className="max-h-48 overflow-y-auto border-b border-slate-200 bg-white py-1.5">
        {groups.map((g, n) => (
          <li key={g.key}>
            <button type="button" onClick={() => { onGroup(g.key); setFilter('') }} aria-current={g.key === group}
              className={clsx('flex w-full gap-2 px-3.5 py-1 text-left text-[13px] transition-colors hover:bg-slate-50',
                g.key === group ? (tone === 'violet' ? 'font-semibold text-violet-700' : 'font-semibold text-brand-700') : 'text-slate-600 hover:text-ink')}>
              <span className="w-6 shrink-0 text-right tnum text-slate-400">{n + 1}.</span><span>{g.title}</span>
            </button>
          </li>
        ))}
      </ol>
      {!group ? <p className="px-4 py-5 text-center text-xs text-slate-400">Choose a category to see its options.</p> : (
        <div>
          <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-3">
            <Search className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter this category…"
              className="h-9 min-w-0 flex-1 bg-transparent text-[13px] placeholder:text-slate-400 focus:outline-none" />
          </div>
          <ul className="max-h-56 overflow-y-auto bg-white p-1.5">
            {loading && <li className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin text-slate-400" /></li>}
            {!loading && shown.length === 0 && <li className="px-3 py-4 text-center text-xs text-slate-400">No matches.</li>}
            {shown.map((i) => {
              const head = i.group && i.group !== lastGroup ? i.group : null
              if (i.group) lastGroup = i.group
              return (
                <li key={i.key}>
                  {head && <p className="px-3 pb-1 pt-2 text-2xs font-semibold uppercase tracking-wide text-slate-400">{head}</p>}
                  <button type="button" onClick={() => onPick(i)} className="w-full rounded-lg px-3 py-1.5 text-left text-[13px] text-slate-700 transition-colors hover:bg-slate-100 hover:text-ink">{i.title}</button>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- Ngành học → CIP 2020
export function FieldOfStudyPicker({ value, onChange, popular }: {
  value: FieldValue | null; onChange: (v: FieldValue | null) => void
  popular?: (CipProgram & { count: number })[]
}) {
  // editing chỉ bật khi bấm Change; KHÔNG khởi tạo từ value: hồ sơ nạp sau lần render đầu (value lúc đó còn null),
  // nếu khởi tạo editing = !value thì ô đã chọn không bao giờ hiện lại → luôn thấy khung tìm kiếm.
  const [editing, setEditing] = useState(false)
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['cip-search', dq], queryFn: () => api.cipSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const [browse, setBrowse] = useState(false)
  const [family, setFamily] = useState('')
  const families = useQuery({ queryKey: ['cip-families'], queryFn: api.cipFamilies, staleTime: Infinity, enabled: browse })
  const programs = useQuery({ queryKey: ['cip-family', family], queryFn: () => api.cipByFamily(family), staleTime: Infinity, enabled: !!family })
  const pick = (field: CipProgram, match: TaxonomyMatch) => { onChange({ field, input: q.trim() || null, match }); setEditing(false); setBrowse(false) }

  if (value && !editing)
    return (
      <Selected icon={<BookOpen />} tone="brand" title={value.field.title}
        group={value.field.series_title && value.field.series_title !== value.field.title ? `${value.field.family_title} · ${value.field.series_title}` : value.field.family_title}
        onEdit={() => { setQ(value.input ?? ''); setEditing(true) }} onClear={() => { onChange(null); setQ(''); setEditing(true) }} />
    )

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, title: c.title, sub: c.family_title, ai: c.match === 'semantic',
    via: c.match === 'dataset_map' ? c.via : null, pick: () => pick(c, c.match),
  }))
  return (
    <div>
      <SearchBox icon={<BookOpen />} tone="brand" placeholder="Search your field, e.g. Computer Science, MBA" initial={q} loading={res.isFetching}
        options={options} onQuery={setQ} onCancel={value ? () => setEditing(false) : undefined}
        empty={<>No matching field. Try another keyword or <button type="button" className="font-semibold text-brand-700 hover:underline" onClick={() => setBrowse(true)}>browse by category</button>.</>}>
      <Quick tone="brand" browse={browse} onBrowse={() => setBrowse(!browse)} label="Browse by category"
        items={q ? [] : (popular ?? []).slice(0, 6).map((p) => ({ key: p.code, title: p.title, pick: () => pick(p, 'browse') }))} />
      {browse && (
        <Browser tone="brand" group={family} onGroup={setFamily} loading={programs.isFetching}
          groups={(families.data ?? []).map((f) => ({ key: f.code, title: f.title }))}
          items={(programs.data ?? []).map((x) => ({ key: x.code, title: x.title, group: x.series_title, data: x }))}
          onPick={(i) => pick(i.data, 'browse')} />
      )}
      </SearchBox>
    </div>
  )
}

// ---------------------------------------------------------------- Mục tiêu nghề → 1 trong 1.016 nghề O*NET-SOC 2019
export function CareerGoalPicker({ value, onChange, popular }: {
  value: CareerValue | null; onChange: (v: CareerValue | null) => void
  popular?: { code: string; title: string; soc_major: string; count: number }[]
}) {
  const [editing, setEditing] = useState(false)   // như FieldOfStudyPicker: không khởi tạo từ value
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['onet-search', dq], queryFn: () => api.onetSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const majors = useQuery({ queryKey: ['soc-majors'], queryFn: api.socMajors, staleTime: Infinity })
  const [browse, setBrowse] = useState(false)
  const [major, setMajor] = useState('')
  const occs = useQuery({ queryKey: ['onet-major', major], queryFn: () => api.onetByMajor(major), staleTime: Infinity, enabled: !!major })
  const majorName = (c: string) => majors.data?.find((m) => m.code === c)?.name ?? ''
  const pickOcc = (o: OnetOccupation, match: TaxonomyMatch) => { onChange({ onet: o, major: { code: o.soc_major, name: o.soc_major_name ?? majorName(o.soc_major) }, input: q.trim() || null, match }); setEditing(false); setBrowse(false) }

  if (value && !editing)
    return (
      <Selected icon={<Briefcase />} tone="violet" title={value.onet.title} group={value.major.name}
        onEdit={() => { setQ(value.input ?? ''); setEditing(true) }} onClear={() => { onChange(null); setQ(''); setEditing(true) }} />
    )

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, title: c.title, sub: c.soc_major_name, ai: c.match === 'semantic', via: c.via, pick: () => pickOcc(c, c.match),
  }))
  return (
    <div>
      <SearchBox icon={<Briefcase />} tone="violet" placeholder="Search a job title, e.g. Software Engineer" initial={q} loading={res.isFetching}
        options={options} onQuery={setQ} onCancel={value ? () => setEditing(false) : undefined}
        empty={<>No matching occupation. Try another keyword or <button type="button" className="font-semibold text-violet-700 hover:underline" onClick={() => setBrowse(true)}>browse by category</button>.</>}>
      <Quick tone="violet" browse={browse} onBrowse={() => setBrowse(!browse)} label="Browse by category"
        items={q ? [] : (popular ?? []).slice(0, 6).map((p) => ({
          key: p.code, title: p.title,
          pick: () => pickOcc({ code: p.code, title: p.title, soc_major: p.soc_major, soc_major_name: majorName(p.soc_major) || null, description: null }, 'browse'),
        }))} />
      {browse && (
        <Browser tone="violet" group={major} onGroup={setMajor} loading={occs.isFetching}
          groups={(majors.data ?? []).map((m) => ({ key: m.code, title: m.name }))}
          items={(occs.data ?? []).map((o) => ({ key: o.code, title: o.title, data: o }))}
          onPick={(i) => pickOcc(i.data, 'browse')} />
      )}
      </SearchBox>
    </div>
  )
}
