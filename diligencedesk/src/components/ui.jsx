export function Check({ className = '' }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M3 8.5l3.2 3.2L13 5" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Spinner({ className = '' }) {
  return (
    <svg viewBox="0 0 16 16" className={`animate-spin ${className}`} aria-hidden="true">
      <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="2"
              fill="none" opacity="0.25" />
      <path d="M14 8a6 6 0 00-6-6" stroke="currentColor" strokeWidth="2"
            fill="none" strokeLinecap="round" />
    </svg>
  )
}

export function Chevron({ open, className = '' }) {
  return (
    <svg viewBox="0 0 16 16" fill="none"
         className={`${className} transition-transform ${open ? 'rotate-90' : ''}`}
         aria-hidden="true">
      <path d="M6 3.5L10.5 8 6 12.5" stroke="currentColor" strokeWidth="1.75"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

const DOT_STYLES = {
  auto:    { cls: 'bg-emerald-500',               label: 'Auto-filled from imported data' },
  partial: { cls: 'bg-amber-400',                 label: 'Partially filled — needs review' },
  locked:  { cls: 'bg-ink-200',                   label: 'Needs a data source you have not imported' },
  manual:  { cls: 'bg-white ring-1 ring-ink-300', label: 'Narrative — must be written by hand' },
}

export function StatusDot({ status }) {
  if (!status) return null
  const s = DOT_STYLES[status]
  return <span title={s.label} className={`inline-block w-2 h-2 rounded-full shrink-0 ${s.cls}`} />
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="block text-[13px] font-medium text-ink-700 mb-1.5">{label}</span>
      {children}
      {hint && <span className="block mt-1 text-xs text-ink-400">{hint}</span>}
    </label>
  )
}

export const inputCls =
  'w-full h-10 px-3 rounded-lg border border-ink-200 bg-white text-sm text-ink-900 ' +
  'placeholder:text-ink-300 outline-none transition ' +
  'focus:border-brand-500 focus:ring-3 focus:ring-brand-100'
