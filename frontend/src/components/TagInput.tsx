import { useId, useState, type KeyboardEvent } from 'react'
import { X } from 'lucide-react'
import { clsx, inputCls } from './ui'

/** Ô nhập nhiều giá trị, gợi ý từ dữ liệu thực tế (datalist). Enter / dấu phẩy để thêm. */
export function TagInput({ value, onChange, suggestions, placeholder, max = 30, renderExtra }: {
  value: string[]; onChange: (v: string[]) => void; suggestions?: string[]; placeholder?: string; max?: number
  renderExtra?: (tag: string) => React.ReactNode
}) {
  const [text, setText] = useState('')
  const id = useId()
  const add = (raw: string) => {
    const t = raw.trim().replace(/[;,]+$/, '')
    if (!t || value.some((v) => v.toLowerCase() === t.toLowerCase()) || value.length >= max) return setText('')
    onChange([...value, t]); setText('')
  }
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(text) }
    else if (e.key === 'Backspace' && !text && value.length) onChange(value.slice(0, -1))
  }
  return (
    <div>
      <div className={clsx(inputCls, 'flex min-h-[38px] cursor-text flex-wrap items-center gap-1.5 py-1.5')}>
        {value.map((t) => (
          <span key={t} className="inline-flex items-center gap-1 rounded-md bg-slate-100 py-0.5 pl-2 pr-0.5 text-xs font-medium text-slate-700">
            {t}{renderExtra?.(t)}
            <button type="button" onClick={() => onChange(value.filter((x) => x !== t))} aria-label={`Remove ${t}`} className="rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700"><X className="h-3 w-3" /></button>
          </span>
        ))}
        <input list={id} value={text} onChange={(e) => { const v = e.target.value; if (suggestions?.includes(v)) add(v); else setText(v) }}
          onKeyDown={onKey} onBlur={() => text && add(text)} placeholder={value.length ? '' : placeholder}
          className="min-w-[160px] flex-1 border-0 bg-transparent p-0.5 text-sm focus:outline-none focus:ring-0" />
        {suggestions && <datalist id={id}>{suggestions.filter((s) => !value.includes(s)).slice(0, 300).map((s) => <option key={s} value={s} />)}</datalist>}
      </div>
    </div>
  )
}
