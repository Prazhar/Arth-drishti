import { useState } from 'react'

export const SERIES = [
  'var(--color-series-1)',
  'var(--color-series-2)',
  'var(--color-series-3)',
  'var(--color-series-4)',
]

export const PAD = { top: 18, right: 16, bottom: 28, left: 48 }
export const W = 660
export const H = 220

export function linear(domain, range) {
  const [d0, d1] = domain
  const [r0, r1] = range
  const span = d1 - d0 || 1
  return (v) => r0 + ((v - d0) / span) * (r1 - r0)
}

export function band(values, [r0, r1], inner = 0.3) {
  const step = (r1 - r0) / Math.max(values.length, 1)
  const w = step * (1 - inner)
  const map = new Map(values.map((v, i) => [v, r0 + i * step + (step - w) / 2]))
  return { x: (v) => map.get(v), width: w, center: (v) => map.get(v) + w / 2 }
}

/** Nice round upper bound so gridlines land on readable numbers. */
export function niceMax(max) {
  if (max <= 0) return 1
  const mag = 10 ** Math.floor(Math.log10(max))
  return Math.ceil(max / mag) * mag
}

function niceStep(rough) {
  if (rough <= 0) return 1
  const mag = 10 ** Math.floor(Math.log10(rough))
  for (const m of [1, 2, 2.5, 5, 10]) if (rough <= m * mag) return m * mag
  return 10 * mag
}

/**
 * Pick the y-domain.
 *
 * Bars must start at zero — a truncated bar misstates the ratio between
 * bars, which is the whole point of the form. Lines encode the *shape* of a
 * change, so they may start anywhere, and forcing them to zero squashes the
 * series into a sliver at the top of an empty plot. Margins moving 30-35%
 * against a 0-100 axis is the usual offender.
 */
export function niceDomain(values, { zeroBase = false } = {}) {
  const clean = values.filter((v) => Number.isFinite(v))
  if (!clean.length) return [0, 1]
  const lo0 = Math.min(...clean)
  const hi0 = Math.max(...clean)
  if (zeroBase) return [Math.min(0, lo0), niceMax(hi0)]
  if (hi0 === lo0) {
    const step = niceStep(Math.abs(hi0) / 4 || 1)
    return [lo0 - step, hi0 + step]
  }
  const pad = (hi0 - lo0) * 0.15
  const step = niceStep((hi0 - lo0 + 2 * pad) / 5)
  let lo = Math.floor((lo0 - pad) / step) * step
  const hi = Math.ceil((hi0 + pad) / step) * step
  if (lo0 >= 0 && lo < 0) lo = 0          // never imply negatives that aren't there
  return [lo, hi]
}

export function Grid({ ticks, y, format }) {
  return (
    <g aria-hidden="true">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)}
                stroke="var(--color-grid)" strokeWidth="1" />
          <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end"
                className="fill-ink-400 tabular-nums" fontSize="11">
            {format(t)}
          </text>
        </g>
      ))}
    </g>
  )
}

export function XLabels({ values, center }) {
  return (
    <g aria-hidden="true">
      {values.map((v) => (
        <text key={v} x={center(v)} y={H - PAD.bottom + 18} textAnchor="middle"
              className="fill-ink-500 tabular-nums" fontSize="11">{v}</text>
      ))}
    </g>
  )
}

export function Legend({ items }) {
  if (items.length < 2) return null
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 px-3 pb-2.5">
      {items.map((it, i) => (
        <span key={it.label} className="flex items-center gap-1.5 text-[11px] text-ink-600">
          <span className="w-2.5 h-2.5 rounded-[3px] shrink-0"
                style={{ background: it.color ?? SERIES[i % SERIES.length] }} />
          {it.label}
        </span>
      ))}
    </div>
  )
}

export function useTooltip() {
  const [tip, setTip] = useState(null)
  const node = tip ? (
    <div className="pointer-events-none absolute z-10 rounded-md bg-ink-900 px-2 py-1.5
                    text-[11px] text-white shadow-lg whitespace-nowrap"
         style={{ left: `${tip.xPct}%`, top: tip.y, transform: 'translate(-50%, -115%)' }}>
      <div className="font-medium">{tip.title}</div>
      {tip.rows.map((r) => (
        <div key={r.label} className="flex items-center gap-1.5 text-ink-200">
          {r.color && <span className="w-2 h-2 rounded-[2px]" style={{ background: r.color }} />}
          <span>{r.label}</span>
          <span className="ml-auto tabular-nums font-medium text-white">{r.value}</span>
        </div>
      ))}
    </div>
  ) : null
  return { tip, setTip, node }
}

export function Figure({ title, note, legend, children }) {
  return (
    <figure className="mt-3 rounded-lg border border-ink-200 bg-white overflow-hidden">
      {title && (
        <figcaption className="px-3 pt-2.5 pb-1 text-[12.5px] font-medium text-ink-800">
          {title}
        </figcaption>
      )}
      {legend}
      <div className="relative px-1">{children}</div>
      {note && (
        <div className="px-3 py-1.5 bg-ink-50 text-[11px] text-ink-400 border-t border-ink-100">
          {note}
        </div>
      )}
    </figure>
  )
}
