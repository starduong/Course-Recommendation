import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, Briefcase, Check, ChevronDown, ExternalLink, Info, LayoutGrid, Loader2, Pencil, Search, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { clsx } from './ui'
import type { CipProgram, OnetOccupation, SocMajor, TaxonomyMatch } from '@/types'

/**
 * Ô chọn có ràng buộc danh mục (docs/TAXONOMY.md):
 * - Ngành học → ngành CIP 2020; Mục tiêu nghề → nghề trong 1.016 nghề O*NET-SOC 2019 (duyệt theo 23 nhóm nghề SOC).
 * - Chọn được NHIỀU (tối đa `max`, mặc định 5): các lựa chọn xếp chồng thành thẻ, khung tìm kiếm + gợi ý phổ biến +
 *   duyệt danh mục luôn hiện bên dưới để thêm lựa chọn tiếp theo. Thẻ đầu tiên là ngành / nghề chính.
 * Người học gõ tự do để TÌM, nhưng chỉ lưu được giá trị đã CHỌN trong danh sách (máy chủ từ chối chữ ngoài danh mục).
 * Giao diện không hiển thị mã danh mục – chỉ tên ngành / nghề và nhóm của nó.
 */

/** fresh = chọn trong phiên này (gửi kèm chữ đã gõ + cách ra mã); lựa chọn nạp từ hồ sơ giữ nguyên thông tin cũ. */
export interface FieldValue { field: CipProgram; input: string | null; match: TaxonomyMatch | null; fresh?: boolean }
export interface CareerValue { onet: OnetOccupation; major: SocMajor; input: string | null; match: TaxonomyMatch | null; fresh?: boolean }

type Tone = 'brand' | 'violet'
const TONE: Record<Tone, { tile: string; ring: string; chip: string }> = {
  brand: { tile: 'bg-brand-50 text-brand-600', ring: 'focus-within:border-brand-500 focus-within:ring-brand-500/15', chip: 'hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700' },
  violet: { tile: 'bg-violet-50 text-violet-600', ring: 'focus-within:border-violet-500 focus-within:ring-violet-500/15', chip: 'hover:border-violet-300 hover:bg-violet-50 hover:text-violet-700' },
}

/** Trang chuẩn của danh mục: CIP 2020 (NCES, y=56 = bản 2020) và O*NET OnLine. */
export const CIP_HOME = 'https://nces.ed.gov/ipeds/cipcode/default.aspx?y=56'
export const cipUrl = (code: string) => `https://nces.ed.gov/ipeds/cipcode/cipdetail.aspx?y=56&cip=${code}`
export const onetUrl = (code: string) => `https://www.onetonline.org/link/summary/${code}`

type TaxInfo = { kind: 'cip' | 'onet'; code: string }

function useDebounced<T>(v: T, ms = 300) {
  const [d, setD] = useState(v)
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t) }, [v, ms])
  return d
}

/** Thẻ đã chọn: biểu tượng + tên + nhóm. Rê chuột → popover định nghĩa của ngành / nghề đó; bấm nút (i) → ghim popover
 *  (không đóng khi rời chuột – tiện khi demo / màn hình cảm ứng), bấm lại hoặc Esc để đóng. */
function Selected({ icon, tone, title, group, info, onClear, onEdit }: {
  icon: ReactNode; tone: Tone; title: string; group: string; info: TaxInfo; onClear: () => void; onEdit: () => void
}) {
  const [hover, setHover] = useState(false)
  const [pinned, setPinned] = useState(false)
  const open = hover || pinned
  const timer = useRef<ReturnType<typeof setTimeout>>()
  const later = (v: boolean, ms: number) => { clearTimeout(timer.current); timer.current = setTimeout(() => setHover(v), ms) }
  useEffect(() => () => clearTimeout(timer.current), [])
  const tipId = useId()
  return (
    <div className="relative" onMouseEnter={() => later(true, 250)} onMouseLeave={() => later(false, 150)}
      onKeyDown={(e) => { if (e.key === 'Escape') { clearTimeout(timer.current); setPinned(false); setHover(false) } }}>
    <div className={clsx('group rounded-xl border bg-white p-3.5 shadow-sm transition-shadow hover:shadow-md', open ? 'border-slate-300' : 'border-slate-200')}>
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
          <button type="button" onClick={() => { clearTimeout(timer.current); if (pinned) setHover(false); setPinned(!pinned) }} aria-label="Show definition"
            aria-expanded={open} aria-pressed={pinned} aria-describedby={open ? tipId : undefined} title={pinned ? 'Hide definition' : 'Pin definition'}
            className={clsx('rounded-lg p-1.5 transition-colors hover:bg-slate-100 hover:text-ink', pinned ? 'bg-slate-100 text-ink' : open ? 'text-ink' : 'text-slate-400')}><Info className="h-4 w-4" /></button>
          <button type="button" onClick={onEdit} aria-label="Change" title="Change" className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-ink"><Pencil className="h-4 w-4" /></button>
          <button type="button" onClick={onClear} aria-label="Remove" title="Remove" className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"><X className="h-4 w-4" /></button>
        </div>
      </div>
    </div>
    {open && <Definition id={tipId} info={info} tone={tone} title={title} group={group} />}
    </div>
  )
}

/** Popover định nghĩa: lấy từ API khi mở (cache vô hạn) – CIP: định nghĩa NCES; O*NET: mô tả nghề đầy đủ. Mã có văn bản bổ
 *  sung (curated_texts.json) hiện thêm một dòng nói văn bản lấy từ đâu. */
function Definition({ id, info, tone, title, group }: { id: string; info: TaxInfo; tone: Tone; title: string; group: string }) {
  const q = useQuery({
    queryKey: ['taxonomy-one', info.kind, info.code], staleTime: Infinity,
    queryFn: async () => {
      if (info.kind === 'cip') { const r = await api.cipOne(info.code); return { text: r.definition ?? null, basis: r.definition_basis ?? null } }
      const r = await api.onetOne(info.code); return { text: r.description, basis: r.description_basis ?? null }
    },
  })
  const cip = info.kind === 'cip'
  return (
    // pt-1.5 nối liền thẻ với popover để rê chuột từ thẻ xuống popover (bấm link) không bị đóng
    <div id={id} role="tooltip" className="absolute inset-x-0 top-full z-30 pt-1.5 animate-fade-in">
      <div className={clsx('rounded-xl border bg-white p-4 shadow-lift', tone === 'brand' ? 'border-brand-100' : 'border-violet-100')}>
        <p className={clsx('text-2xs font-semibold uppercase tracking-wider', tone === 'brand' ? 'text-brand-600' : 'text-violet-600')}>
          {cip ? 'CIP 2020 definition' : 'O*NET occupation description'}{q.data?.basis ? ' · expanded' : ''}
        </p>
        <p className="mt-1 text-sm font-semibold text-ink">{title}</p>
        <p className="text-xs text-slate-500">{group}</p>
        <div className="mt-2.5 max-h-52 overflow-y-auto border-t border-slate-100 pt-2.5 text-[13px] leading-relaxed text-slate-700">
          {q.isLoading ? <span className="flex items-center gap-2 text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" />Loading…</span>
            : q.data?.text || <span className="text-slate-400">No definition available.</span>}
        </div>
        <a href={cip ? cipUrl(info.code) : onetUrl(info.code)} target="_blank" rel="noopener noreferrer"
          className={clsx('mt-3 inline-flex items-center gap-1 text-xs font-semibold hover:underline', tone === 'brand' ? 'text-brand-700' : 'text-violet-700')}>
          {cip ? `CIP ${info.code} on NCES` : `${info.code} on O*NET OnLine`}<ExternalLink className="h-3 w-3" />
        </a>
      </div>
    </div>
  )
}

interface Opt { key: string; title: string; sub: ReactNode; via?: string | null; added?: boolean; pick: () => void }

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
    else if (e.key === 'Enter') { e.preventDefault(); if (!options[hi]?.added) options[hi]?.pick() }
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
            <button type="button" key={o.key} role="option" aria-selected={i === hi} aria-disabled={o.added} onMouseEnter={() => setHi(i)} onMouseDown={(e) => e.preventDefault()} onClick={o.added ? undefined : o.pick}
              className={clsx('flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors', o.added ? 'cursor-default opacity-60' : i === hi ? 'bg-slate-100' : 'hover:bg-slate-50')}>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-medium text-slate-800">{o.title}</span>
                <span className="block truncate text-xs text-slate-400">{o.via ? <>Matched “{o.via}” · </> : null}{o.sub}</span>
              </span>
              {o.added && <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-2xs font-medium text-emerald-700"><Check className="h-3 w-3" />Added</span>}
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

/** Gợi ý nhanh (chip, 3 mục chọn sẵn – course_service.SUGGESTED_*) + nút mở danh mục theo nhóm. */
function Quick({ items, tone, browse, onBrowse, label }: {
  items: { key: string; title: string; pick: () => void }[]; tone: Tone; browse: boolean; onBrowse: () => void; label: string
}) {
  return (
    <div className="mt-2.5 space-y-2">
      {items.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-0.5 text-2xs font-semibold uppercase tracking-wide text-slate-400">Suggested</span>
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

/** Đã đủ số lựa chọn: khung tìm kiếm ẩn đi, nhắc gỡ bớt một thẻ để thêm. */
function MaxNote({ max, noun }: { max: number; noun: string }) {
  return (
    <p className="flex items-center gap-1.5 rounded-xl border border-dashed border-slate-200 bg-slate-50/60 px-3.5 py-2.5 text-xs text-slate-500">
      <Info className="h-3.5 w-3.5 shrink-0" />You’ve added the maximum of {max} {noun}. Remove one to add another.
    </p>
  )
}

/** Thoát chế độ đổi thẻ, giữ nguyên lựa chọn cũ. */
function CancelEdit({ onClick }: { onClick: () => void }) {
  return <button type="button" onClick={onClick} className="mt-1.5 text-xs font-semibold text-slate-500 hover:text-ink">Cancel change</button>
}

/** Cập nhật danh sách khi chọn: thay thẻ đang sửa hoặc thêm vào cuối; bỏ qua mã đã có ở thẻ khác. */
function placeChoice<T>(list: T[], item: T, editing: number | null, keyOf: (x: T) => string, max: number): T[] | null {
  const k = keyOf(item)
  if (list.some((x, i) => keyOf(x) === k && i !== editing)) return null
  if (editing !== null) return list.map((x, i) => (i === editing ? item : x))
  return list.length >= max ? null : [...list, item]
}

// ---------------------------------------------------------------- Ngành học → CIP 2020 (nhiều ngành)
export function FieldOfStudyPicker({ value, onChange, popular, max = 5 }: {
  value: FieldValue[]; onChange: (v: FieldValue[]) => void
  popular?: (CipProgram & { count: number })[]; max?: number
}) {
  // editing = chỉ số thẻ đang đổi (khung tìm hiện tại chỗ thẻ đó); null = khung tìm ở cuối dùng để THÊM ngành
  const [editing, setEditing] = useState<number | null>(null)
  const [nonce, setNonce] = useState(0)        // đổi key → khung tìm mới, ô nhập trống sau mỗi lần chọn
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['cip-search', dq], queryFn: () => api.cipSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const [browse, setBrowse] = useState(false)
  const [family, setFamily] = useState('')
  const families = useQuery({ queryKey: ['cip-families'], queryFn: api.cipFamilies, staleTime: Infinity, enabled: browse })
  const programs = useQuery({ queryKey: ['cip-family', family], queryFn: () => api.cipByFamily(family), staleTime: Infinity, enabled: !!family })
  const taken = (code: string) => value.some((v, i) => v.field.code === code && i !== editing)
  const reset = () => { setEditing(null); setBrowse(false); setQ(''); setNonce((n) => n + 1) }
  const pick = (field: CipProgram, match: TaxonomyMatch) => {
    const next = placeChoice(value, { field, input: q.trim() || null, match, fresh: true }, editing, (x) => x.field.code, max)
    if (next) onChange(next)
    reset()
  }
  const remove = (i: number) => {
    onChange(value.filter((_, j) => j !== i))
    if (editing !== null && i < editing) setEditing(editing - 1)
  }

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, title: c.title, sub: c.family_title, added: taken(c.code),
    via: c.match === 'dataset_map' ? c.via : null, pick: () => pick(c, c.match),
  }))
  const editor = (initial: string, onCancel?: () => void) => (
    <SearchBox key={`${editing ?? 'add'}-${nonce}`} icon={<BookOpen />} tone="brand" initial={initial} loading={res.isFetching}
      placeholder={value.length && editing === null ? 'Add another field, e.g. Data Science, Finance' : 'Search your field, e.g. Computer Science, MBA'}
      options={options} onQuery={setQ} onCancel={onCancel}
      empty={<>No matching field. Try another keyword or <button type="button" className="font-semibold text-brand-700 hover:underline" onClick={() => setBrowse(true)}>browse by category</button>.</>}>
      <Quick tone="brand" browse={browse} onBrowse={() => setBrowse(!browse)} label="Browse by category"
        items={q ? [] : (popular ?? []).filter((p) => !taken(p.code)).slice(0, 6).map((p) => ({ key: p.code, title: p.title, pick: () => pick(p, 'browse') }))} />
      {browse && (
        <Browser tone="brand" group={family} onGroup={setFamily} loading={programs.isFetching}
          groups={(families.data ?? []).map((f) => ({ key: f.code, title: f.title }))}
          items={(programs.data ?? []).filter((x) => !taken(x.code)).map((x) => ({ key: x.code, title: x.title, group: x.series_title, data: x }))}
          onPick={(i) => pick(i.data, 'browse')} />
      )}
    </SearchBox>
  )

  return (
    <div className="space-y-2">
      {value.map((v, i) => editing === i ? <div key={v.field.code}>{editor(v.input ?? '', reset)}<CancelEdit onClick={reset} /></div> : (
        <Selected key={v.field.code} icon={<BookOpen />} tone="brand" title={v.field.title} info={{ kind: 'cip', code: v.field.code }}
          group={v.field.series_title && v.field.series_title !== v.field.title ? `${v.field.family_title} · ${v.field.series_title}` : v.field.family_title}
          onEdit={() => { setQ(v.input ?? ''); setBrowse(false); setEditing(i); setNonce((n) => n + 1) }} onClear={() => remove(i)} />
      ))}
      {editing === null && (value.length >= max ? <MaxNote max={max} noun="fields" /> : editor(''))}
    </div>
  )
}

// ---------------------------------------------------------------- Mục tiêu nghề → nghề O*NET-SOC 2019 (nhiều nghề)
export function CareerGoalPicker({ value, onChange, popular, max = 5 }: {
  value: CareerValue[]; onChange: (v: CareerValue[]) => void
  popular?: { code: string; title: string; soc_major: string; count: number }[]; max?: number
}) {
  const [editing, setEditing] = useState<number | null>(null)   // như FieldOfStudyPicker
  const [nonce, setNonce] = useState(0)
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['onet-search', dq], queryFn: () => api.onetSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const majors = useQuery({ queryKey: ['soc-majors'], queryFn: api.socMajors, staleTime: Infinity })
  const [browse, setBrowse] = useState(false)
  const [major, setMajor] = useState('')
  const occs = useQuery({ queryKey: ['onet-major', major], queryFn: () => api.onetByMajor(major), staleTime: Infinity, enabled: !!major })
  const majorName = (c: string) => majors.data?.find((m) => m.code === c)?.name ?? ''
  const taken = (code: string) => value.some((v, i) => v.onet.code === code && i !== editing)
  const reset = () => { setEditing(null); setBrowse(false); setQ(''); setNonce((n) => n + 1) }
  const pickOcc = (o: OnetOccupation, match: TaxonomyMatch) => {
    const item = { onet: o, major: { code: o.soc_major, name: o.soc_major_name ?? majorName(o.soc_major) }, input: q.trim() || null, match, fresh: true }
    const next = placeChoice(value, item, editing, (x) => x.onet.code, max)
    if (next) onChange(next)
    reset()
  }
  const remove = (i: number) => {
    onChange(value.filter((_, j) => j !== i))
    if (editing !== null && i < editing) setEditing(editing - 1)
  }

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, title: c.title, sub: c.soc_major_name, via: c.via, added: taken(c.code),
    pick: () => pickOcc(c, c.match),
  }))
  const editor = (initial: string, onCancel?: () => void) => (
    <SearchBox key={`${editing ?? 'add'}-${nonce}`} icon={<Briefcase />} tone="violet" initial={initial} loading={res.isFetching}
      placeholder={value.length && editing === null ? 'Add another career goal, e.g. Data Analyst' : 'Search a job title, e.g. Software Engineer'}
      options={options} onQuery={setQ} onCancel={onCancel}
      empty={<>No matching occupation. Try another keyword or <button type="button" className="font-semibold text-violet-700 hover:underline" onClick={() => setBrowse(true)}>browse by category</button>.</>}>
      <Quick tone="violet" browse={browse} onBrowse={() => setBrowse(!browse)} label="Browse by category"
        items={q ? [] : (popular ?? []).filter((p) => !taken(p.code)).slice(0, 6).map((p) => ({
          key: p.code, title: p.title,
          pick: () => pickOcc({ code: p.code, title: p.title, soc_major: p.soc_major, soc_major_name: majorName(p.soc_major) || null, description: null }, 'browse'),
        }))} />
      {browse && (
        <Browser tone="violet" group={major} onGroup={setMajor} loading={occs.isFetching}
          groups={(majors.data ?? []).map((m) => ({ key: m.code, title: m.name }))}
          items={(occs.data ?? []).filter((o) => !taken(o.code)).map((o) => ({ key: o.code, title: o.title, data: o }))}
          onPick={(i) => pickOcc(i.data, 'browse')} />
      )}
    </SearchBox>
  )

  return (
    <div className="space-y-2">
      {value.map((v, i) => editing === i ? <div key={v.onet.code}>{editor(v.input ?? '', reset)}<CancelEdit onClick={reset} /></div> : (
        <Selected key={v.onet.code} icon={<Briefcase />} tone="violet" title={v.onet.title} group={v.major.name} info={{ kind: 'onet', code: v.onet.code }}
          onEdit={() => { setQ(v.input ?? ''); setBrowse(false); setEditing(i); setNonce((n) => n + 1) }} onClear={() => remove(i)} />
      ))}
      {editing === null && (value.length >= max ? <MaxNote max={max} noun="career goals" /> : editor(''))}
    </div>
  )
}
