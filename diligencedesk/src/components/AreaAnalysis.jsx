import { BarChart, LineChart } from './charts'

const PILL = {
  'Favourable': 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  'Mixed': 'bg-amber-50 text-amber-800 ring-amber-200',
  'Concern': 'bg-red-50 text-red-700 ring-red-200',
  'Review': 'bg-brand-50 text-brand-700 ring-brand-100',
  'No material change': 'bg-ink-100 text-ink-600 ring-ink-200',
  'Not available': 'bg-ink-50 text-ink-400 ring-ink-200',
}
const GLYPH = {
  'Favourable': '●', 'Mixed': '▲', 'Concern': '■', 'Review': '◆',
  'No material change': '–', 'Not available': '○',
}
const DOT = {
  'Favourable': 'bg-emerald-500',
  'Mixed': 'bg-amber-400',
  'Concern': 'bg-red-500',
  'Review': 'bg-brand-500',
  'No material change': 'bg-ink-300',
  'Not available': 'bg-white ring-1 ring-ink-300',
}

export function Pill({ verdict }) {
  if (!verdict) return null
  return (
    <span className={`shrink-0 inline-flex items-center gap-1.5 text-[11px] font-medium
                      rounded-full px-2 py-0.5 ring-1 ${PILL[verdict] ?? PILL['Not available']}`}>
      <span aria-hidden="true">{GLYPH[verdict]}</span>{verdict}
    </span>
  )
}

/** Sidebar marker. Unlike StatusDot this renders for grouping nodes too, so a
 *  roll-up verdict on Income Statement / Balance Sheet Analysis is visible. */
export function VerdictDot({ verdict }) {
  if (!verdict) return null
  return <span title={verdict}
               className={`inline-block w-2 h-2 rounded-full shrink-0 ${DOT[verdict] ?? DOT['Not available']}`} />
}

/** One measure's series. Named apart from Workspace's own `Chart`, which takes
 *  a spec and resolves concepts itself — these are not interchangeable. */
function ReadingChart({ reading }) {
  const points = reading.periods.map((p, i) => ({ period: p, value: reading.values[i] }))
  if (points.length < 2) return null
  const decimals = reading.unit === 'x' ? 2 : reading.unit === ' cr' ? 0 : 1
  const note = 'Computed from the extracted statements; every figure traces to a source page.'
  return reading.chart === 'bar'
    ? <BarChart data={points} title={reading.label} note={note}
                unit={reading.unit} decimals={decimals} />
    : <LineChart series={[{ label: reading.label, points }]} title={reading.label}
                 note={note} unit={reading.unit} decimals={decimals} />
}

function List({ title, items, tone }) {
  return (
    <div>
      <h4 className={`text-[12px] font-semibold uppercase tracking-wide ${tone}`}>{title}</h4>
      <ul className="mt-1.5 space-y-1 text-[13px] text-ink-700">
        {items.length
          ? items.map((t) => <li key={t}>{t}</li>)
          : <li className="text-ink-400">None from the figures available.</li>}
      </ul>
    </div>
  )
}

/**
 * The per-area analysis, rendered inside its report section.
 *
 * Charts stack one per row rather than two-up: the report column is 768px, and
 * splitting that in two leaves each chart around 340px — against a 660-unit
 * viewBox the axis labels would render at about 6px.
 */
export default function AreaAnalysis({ area }) {
  if (!area) return null
  const charts = area.readings.filter((r) => r.chart)

  return (
    <div className="mt-3">
      {area.note === 'cash-flow-not-extracted' && (
        <p className="text-[13px] text-ink-400">
          The cash flow statement is not extracted yet, so this area cannot be assessed.
        </p>
      )}

      {charts.map((r) => <ReadingChart key={r.concept} reading={r} />)}

      {area.readings.length > 0 && (
        <>
          <h4 className="mt-4 text-[12px] font-semibold uppercase tracking-wide text-ink-500">
            Trend analysis
          </h4>
          <ul className="mt-1.5 space-y-1">
            {area.readings.map((r) => (
              <li key={r.concept}
                  className="flex gap-2 text-[13.5px] leading-relaxed text-ink-800">
                <span className="mt-[7px] w-1 h-1 rounded-full bg-ink-400 shrink-0" />
                <span>{r.text}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {(area.positives.length > 0 || area.concerns.length > 0 || area.readings.length > 0) && (
        <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
          <List title="Positives" items={area.positives} tone="text-emerald-700" />
          <List title="Concerns / points to check" items={area.concerns} tone="text-red-700" />
        </div>
      )}

      {area.rollup_of > 0 && (
        <p className="mt-3 text-[11.5px] text-ink-400">
          Rolled up from {area.rollup_of} areas below.
        </p>
      )}
    </div>
  )
}
