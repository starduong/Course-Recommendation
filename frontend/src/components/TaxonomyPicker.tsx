import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, Briefcase, ChevronDown, Loader2, Search, Sparkles, X } from 'lucide-react'
import { api } from '@/api/endpoints'
import { clsx, inputCls, selectCls } from './ui'
import type { IscedField, OnetOccupation, SocMajor, TaxonomyMatch } from '@/types'

/**
 * Ô chọn có ràng buộc danh mục (docs/TAXONOMY.md):
 * - Ngành học → 1 mã ISCED-F 2013 detailed (109 mã chọn được; 9999 "Field unknown" bị loại).
 * - Mục tiêu nghề → 1 nghề O*NET-SOC 2019, hoặc chỉ 1 nhóm nghề lớn SOC major khi không có nghề phù hợp.
 * Người học gõ tự do để TÌM, nhưng chỉ lưu được giá trị đã CHỌN trong danh sách (máy chủ từ chối chữ ngoài danh mục,
 * kể cả chữ cũ của hồ sơ trước khi ràng buộc) – giống bước "người phân xử"
 * của notebook, chỉ khác là người học chọn thay cho LLM.
 */

export interface FieldValue { field: IscedField; input: string | null; match: TaxonomyMatch | null }
export interface CareerValue { onet: OnetOccupation | null; major: SocMajor; input: string | null; match: TaxonomyMatch | null }

function useDebounced<T>(v: T, ms = 300) {
  const [d, setD] = useState(v)
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t) }, [v, ms])
  return d
}

const MATCH_TONE: Partial<Record<TaxonomyMatch, string>> = {
  rule: 'bg-emerald-50 text-emerald-700', exact_name: 'bg-emerald-50 text-emerald-700', exact_title: 'bg-emerald-50 text-emerald-700',
  alt_title: 'bg-emerald-50 text-emerald-700', code: 'bg-emerald-50 text-emerald-700', dataset_map: 'bg-sky-50 text-sky-700',
  lexical: 'bg-slate-100 text-slate-600', semantic: 'bg-violet-50 text-violet-700', soc_major: 'bg-amber-50 text-amber-700',
}

function MatchTag({ match, label, score }: { match: TaxonomyMatch; label: string; score?: number }) {
  return (
    <span className={clsx('inline-flex h-5 shrink-0 items-center gap-1 rounded px-1.5 text-2xs font-medium', MATCH_TONE[match] ?? 'bg-slate-100 text-slate-600')}>
      {match === 'semantic' && <Sparkles className="h-3 w-3" />}{label}{match === 'semantic' && score != null && <span className="tnum opacity-70">{score.toFixed(2)}</span>}
    </span>
  )
}

/** Ô đã chọn: mã + tên chuẩn + thứ bậc + cách ra mã. */
function Selected({ code, title, path, tag, onClear, onEdit, note }: {
  code: string; title: string; path: ReactNode; tag?: ReactNode; onClear: () => void; onEdit: () => void; note?: ReactNode
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2.5">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 shrink-0 rounded bg-brand-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-brand-700">{code}</span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-slate-900">{title}</p>
          <p className="mt-0.5 text-xs text-slate-500">{path}</p>
          {(tag || note) && <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">{tag}{note}</div>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" onClick={onEdit} className="rounded px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800">Change</button>
          <button type="button" onClick={onClear} aria-label="Clear" className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><X className="h-4 w-4" /></button>
        </div>
      </div>
    </div>
  )
}

function Legacy({ text }: { text: string }) {
  return (
    <p className="mb-2 flex items-start gap-1.5 rounded-md bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span>Giá trị cũ “{text}” chưa thuộc danh mục chuẩn. Hãy tìm và chọn lại một mục trong danh sách.</span>
    </p>
  )
}

interface Opt { key: string; code: string; title: string; sub: ReactNode; match: TaxonomyMatch; label: string; score?: number; via?: string | null; review?: boolean; pick: () => void }

/** Khung tìm kiếm + danh sách ứng viên, điều khiển bằng bàn phím. */
function SearchBox({ placeholder, initial, loading, options, extra, onQuery, onCancel, empty, icon }: {
  placeholder: string; initial: string; loading: boolean; options: Opt[]; extra?: ReactNode; onQuery: (q: string) => void
  onCancel?: () => void; empty: ReactNode; icon: ReactNode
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
      <div className="relative">
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 [&>svg]:h-4 [&>svg]:w-4">{icon}</span>
        <input className={clsx(inputCls, 'pl-9 pr-9')} value={q} placeholder={placeholder} role="combobox" aria-expanded={open} aria-controls={id}
          autoComplete="off" onChange={(e) => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
        <span className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">{loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}</span>
      </div>
      {open && q.trim() && (
        <div id={id} role="listbox" className="absolute z-30 mt-1 max-h-[360px] w-full overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
          {options.length === 0 && !loading && <div className="px-3 py-3 text-[13px] text-slate-500">{empty}</div>}
          {options.map((o, i) => (
            <button type="button" key={o.key} role="option" aria-selected={i === hi} onMouseEnter={() => setHi(i)} onMouseDown={(e) => e.preventDefault()} onClick={o.pick}
              className={clsx('flex w-full items-start gap-2.5 px-3 py-2 text-left', i === hi ? 'bg-brand-50/70' : 'hover:bg-slate-50')}>
              <span className="mt-0.5 shrink-0 font-mono text-xs text-slate-400">{o.code}</span>
              <span className="min-w-0 flex-1">
                <span className="block text-[13px] font-medium text-slate-800">{o.title}</span>
                <span className="block truncate text-xs text-slate-400">{o.via ? <>qua “{o.via}” · </> : null}{o.sub}</span>
              </span>
              <MatchTag match={o.match} label={o.label} score={o.score} />
            </button>
          ))}
          {extra}
        </div>
      )}
      {!open && q.trim() && (
        <p className="mt-1.5 flex items-center gap-1.5 text-xs text-amber-700">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />Chưa chọn – chữ gõ tự do không được lưu. Hãy chọn một mục trong danh sách.
        </p>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- Ngành học → ISCED
export function FieldOfStudyPicker({ value, legacyText, onChange, popular }: {
  value: FieldValue | null; legacyText?: string | null; onChange: (v: FieldValue | null) => void
  popular?: { code: string; name: string; count: number }[]
}) {
  const [editing, setEditing] = useState(!value)
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['isced-search', dq], queryFn: () => api.iscedSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const all = useQuery({ queryKey: ['isced-all'], queryFn: api.iscedAll, staleTime: Infinity })
  const [browse, setBrowse] = useState(false)
  const byCode = useMemo(() => new Map(all.data?.map((x) => [x.code, x])), [all.data])
  const pick = (field: IscedField, match: TaxonomyMatch) => { onChange({ field, input: q.trim() || null, match }); setEditing(false); setBrowse(false) }

  if (value && !editing)
    return (
      <Selected code={value.field.code} title={value.field.name}
        path={<>{value.field.broad_code} {value.field.broad_name} › {value.field.narrow_code} {value.field.narrow_name}</>}
        tag={<span>ISCED-F 2013</span>} note={value.input && value.input !== value.field.name ? <span>Đã nhập: “{value.input}”</span> : null}
        onEdit={() => { setQ(value.input ?? ''); setEditing(true) }} onClear={() => { onChange(null); setQ(''); setEditing(true) }} />
    )

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, code: c.code, title: c.name, sub: <>{c.broad_name} › {c.narrow_name}</>, match: c.match, label: c.match_label,
    score: c.score, via: c.match === 'dataset_map' ? c.via : null, pick: () => pick(c, c.match),
  }))
  return (
    <div>
      {legacyText && !value && <Legacy text={legacyText} />}
      <SearchBox icon={<BookOpen />} placeholder="Gõ tên ngành, vd. Computer Science, MBA, Data Science…" initial={q} loading={res.isFetching}
        options={options} onQuery={setQ} onCancel={value ? () => setEditing(false) : undefined}
        empty={<>Không tìm thấy ngành phù hợp trong ISCED-F 2013. Thử từ khác hoặc <button type="button" className="font-medium text-brand-700" onClick={() => setBrowse(true)}>duyệt danh mục</button>.</>} />
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {!q && popular?.slice(0, 8).map((p) => (
          <button type="button" key={p.code} disabled={!byCode.get(p.code)} onClick={() => byCode.get(p.code) && pick(byCode.get(p.code)!, 'browse')}
            className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-slate-600 hover:border-brand-300 hover:text-brand-700">{p.name}</button>
        ))}
        <button type="button" onClick={() => setBrowse(!browse)} className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800">
          Duyệt {all.data?.length ?? 109} ngành ISCED<ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', browse && 'rotate-180')} />
        </button>
      </div>
      {browse && (
        <select className={clsx(selectCls, 'mt-2')} size={8} value="" onChange={(e) => { const f = byCode.get(e.target.value); if (f) pick(f, 'browse') }}>
          {groupBy(all.data ?? [], (x) => `${x.broad_code} ${x.broad_name}`).map(([g, xs]) => (
            <optgroup key={g} label={g}>{xs.map((x) => <option key={x.code} value={x.code}>{x.code} · {x.name}</option>)}</optgroup>
          ))}
        </select>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- Mục tiêu nghề → O*NET (lùi về SOC major)
export function CareerGoalPicker({ value, legacyText, onChange, popular }: {
  value: CareerValue | null; legacyText?: string | null; onChange: (v: CareerValue | null) => void
  popular?: { code: string; title: string; soc_major: string; count: number }[]
}) {
  const [editing, setEditing] = useState(!value)
  const [q, setQ] = useState('')
  const dq = useDebounced(q.trim())
  const res = useQuery({ queryKey: ['onet-search', dq], queryFn: () => api.onetSearch(dq), enabled: dq.length > 0, staleTime: 300_000 })
  const majors = useQuery({ queryKey: ['soc-majors'], queryFn: api.socMajors, staleTime: Infinity })
  const [majorOnly, setMajorOnly] = useState(false)
  const majorName = (c: string) => majors.data?.find((m) => m.code === c)?.name ?? c
  const pickOcc = (o: OnetOccupation, match: TaxonomyMatch) => { onChange({ onet: o, major: { code: o.soc_major, name: o.soc_major_name ?? majorName(o.soc_major) }, input: q.trim() || null, match }); setEditing(false); setMajorOnly(false) }
  const pickMajor = (m: SocMajor) => { onChange({ onet: null, major: m, input: q.trim() || null, match: 'soc_major' }); setEditing(false); setMajorOnly(false) }

  if (value && !editing)
    return value.onet ? (
      <Selected code={value.onet.code} title={value.onet.title} path={<>{value.major.code} {value.major.name}</>} tag={<span>O*NET-SOC 2019</span>}
        note={value.input && value.input !== value.onet.title ? <span>Đã nhập: “{value.input}”</span> : null}
        onEdit={() => { setQ(value.input ?? ''); setEditing(true) }} onClear={() => { onChange(null); setQ(''); setEditing(true) }} />
    ) : (
      <Selected code={value.major.code} title={value.major.name} path="Chỉ nhóm nghề lớn (SOC major) – chưa chọn nghề cụ thể"
        tag={<MatchTag match="soc_major" label="Chỉ nhóm nghề lớn" />} note={value.input ? <span>Đã nhập: “{value.input}”</span> : null}
        onEdit={() => { setQ(value.input ?? ''); setEditing(true) }} onClear={() => { onChange(null); setQ(''); setEditing(true) }} />
    )

  const options: Opt[] = (res.data?.items ?? []).map((c) => ({
    key: c.code, code: c.code, title: c.title, sub: c.soc_major_name, match: c.match, label: c.match_label, score: c.score,
    via: c.via, pick: () => pickOcc(c, c.match),
  }))
  const majorOpts = res.data?.soc_majors ?? []
  return (
    <div>
      {legacyText && !value && <Legacy text={legacyText} />}
      <SearchBox icon={<Briefcase />} placeholder="Gõ nghề mong muốn, vd. Software Engineer, Data Scientist…" initial={q} loading={res.isFetching}
        options={options} onQuery={setQ} onCancel={value ? () => setEditing(false) : undefined}
        empty="Không có nghề O*NET phù hợp. Bạn có thể chỉ chọn nhóm nghề lớn bên dưới."
        extra={majorOpts.length > 0 && (
          <div className="border-t border-slate-100 px-3 pb-1 pt-2">
            <p className="mb-1 text-2xs font-medium uppercase tracking-wide text-slate-400">Chưa có nghề cụ thể? Chỉ chọn nhóm nghề</p>
            <div className="flex flex-wrap gap-1.5 pb-1">
              {majorOpts.map((m) => (
                <button type="button" key={m.code} onMouseDown={(e) => e.preventDefault()} onClick={() => pickMajor(m)}
                  className="rounded-full border border-amber-200 bg-amber-50/60 px-2.5 py-0.5 text-xs text-amber-800 hover:border-amber-400">{m.code} · {m.name}</button>
              ))}
            </div>
          </div>
        )} />
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {!q && popular?.slice(0, 8).map((p) => (
          <button type="button" key={p.code} onClick={() => pickOcc({ code: p.code, title: p.title, soc_major: p.soc_major, soc_major_name: majorName(p.soc_major), description: null }, 'browse')}
            className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-slate-600 hover:border-brand-300 hover:text-brand-700">{p.title}</button>
        ))}
        <button type="button" onClick={() => setMajorOnly(!majorOnly)} className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800">
          Chỉ chọn nhóm nghề (23 nhóm SOC)<ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', majorOnly && 'rotate-180')} />
        </button>
      </div>
      {majorOnly && (
        <select className={clsx(selectCls, 'mt-2')} value="" onChange={(e) => { const m = majors.data?.find((x) => x.code === e.target.value); if (m) pickMajor(m) }}>
          <option value="" disabled>— Chọn nhóm nghề lớn —</option>
          {majors.data?.map((m) => <option key={m.code} value={m.code}>{m.code} · {m.name}</option>)}
        </select>
      )}
    </div>
  )
}

function groupBy<T>(xs: T[], key: (x: T) => string): [string, T[]][] {
  const m = new Map<string, T[]>()
  for (const x of xs) { const k = key(x); m.set(k, [...(m.get(k) ?? []), x]) }
  return [...m.entries()]
}
