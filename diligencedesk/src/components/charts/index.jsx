import {
  SERIES, PAD, W, H, linear, band, niceMax, niceDomain, Grid, XLabels, Legend,
  useTooltip, Figure,
} from './primitives'

const num = (v, d = 0) =>
  v == null ? '—' : v.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d })

/** Enough decimals for the axis labels to stay distinct at this magnitude. */
const tickDecimals = (max) => (Math.abs(max) < 1 ? 2 : Math.abs(max) < 10 ? 1 : 0)

/** Rounded only at the data end, anchored square to the baseline. */
function barPath(x, y, w, h, r = 4) {
  if (h <= 0) return ''
  const rr = Math.min(r, w / 2, h)
  return `M${x},${y + h} L${x},${y + rr} Q${x},${y} ${x + rr},${y}
          L${x + w - rr},${y} Q${x + w},${y} ${x + w},${y + rr} L${x + w},${y + h} Z`
}

export function BarChart({ data, title, note, unit = '', decimals = 0 }) {
  const { setTip, node } = useTooltip()
  const periods = data.map((d) => d.period)
  const max = niceMax(Math.max(...data.map((d) => d.value), 0))
  const y = linear([0, max], [H - PAD.bottom, PAD.top])
  const x = band(periods, [PAD.left, W - PAD.right])
  const ticks = [0, max / 2, max]
  const td = tickDecimals(max)
  // Label the endpoint and the peak only — a number over every bar is noise.
  const peak = data.reduce((a, b) => (b.value > a.value ? b : a), data[0])
  const labelled = new Set([data[data.length - 1]?.period, peak?.period])

  return (
    <Figure title={title} note={note}>
      {node}
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img">
        <Grid ticks={ticks} y={y} format={(t) => num(t, td)} />
        <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)}
              stroke="var(--color-axis)" strokeWidth="1" />
        {data.map((d) => (
          <g key={d.period}
             onMouseEnter={() => setTip({
               xPct: (x.center(d.period) / W) * 100, y: y(d.value),
               title: d.period, rows: [{ label: title ?? 'Value', value: `${num(d.value, decimals)}${unit}` }],
             })}
             onMouseLeave={() => setTip(null)}>
            <rect x={x.x(d.period)} y={PAD.top} width={x.width} height={H - PAD.bottom - PAD.top}
                  fill="transparent" />
            <path d={barPath(x.x(d.period), y(d.value), x.width, y(0) - y(d.value))}
                  fill={SERIES[0]} />
            {labelled.has(d.period) && (
              <text x={x.center(d.period)} y={y(d.value) - 6} textAnchor="middle"
                    className="fill-ink-700 tabular-nums" fontSize="11" fontWeight="500">
                {num(d.value, decimals)}
              </text>
            )}
          </g>
        ))}
        <XLabels values={periods} center={x.center} />
      </svg>
    </Figure>
  )
}

export function LineChart({ series, title, note, unit = '', decimals = 1 }) {
  const { setTip, node } = useTooltip()
  const periods = series[0]?.points.map((p) => p.period) ?? []
  const all = series.flatMap((s) => s.points.map((p) => p.value))
  const [min, max] = niceDomain(all)
  const y = linear([min, max], [H - PAD.bottom, PAD.top])
  const x = band(periods, [PAD.left, W - PAD.right], 0)

  return (
    <Figure title={title} note={note}
            legend={<Legend items={series.map((s, i) => ({ label: s.label, color: SERIES[i] }))} />}>
      {node}
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img">
        <Grid ticks={[min, (min + max) / 2, max]} y={y}
              format={(t) => num(t, tickDecimals(max - min))} />
        {min > 0 && (
          <text x={W - PAD.right} y={H - 4} textAnchor="end"
                className="fill-ink-300" fontSize="9.5">axis does not start at zero</text>
        )}
        {series.map((s, i) => (
          <g key={s.label}>
            <polyline
              points={s.points.map((p) => `${x.center(p.period)},${y(p.value)}`).join(' ')}
              fill="none" stroke={SERIES[i]} strokeWidth="2"
              strokeLinejoin="round" strokeLinecap="round" />
            {s.points.map((p) => (
              <circle key={p.period} cx={x.center(p.period)} cy={y(p.value)} r="4.5"
                      fill={SERIES[i]} stroke="#fff" strokeWidth="2" />
            ))}
          </g>
        ))}
        {/* one hit zone per period drives a shared crosshair tooltip */}
        {periods.map((p) => (
          <rect key={p} x={x.center(p) - x.width / 2 - 8} y={PAD.top}
                width={x.width + 16} height={H - PAD.bottom - PAD.top} fill="transparent"
                onMouseEnter={() => setTip({
                  xPct: (x.center(p) / W) * 100, y: PAD.top + 10, title: p,
                  rows: series.map((s, i) => ({
                    label: s.label, color: SERIES[i],
                    value: `${num(s.points.find((q) => q.period === p)?.value, decimals)}${unit}`,
                  })),
                })}
                onMouseLeave={() => setTip(null)} />
        ))}
        <XLabels values={periods} center={x.center} />
      </svg>
    </Figure>
  )
}

export function StackedBar({ periods, series, title, note }) {
  const { setTip, node } = useTooltip()
  // Scale to the tallest stack rather than to 100, which would leave half the
  // plot empty when the components only add to ~50% of sales.
  const totals = periods.map((p) => series.reduce((a, s) => a + (s.values[p] ?? 0), 0))
  const max = niceMax(Math.max(...totals, 0))
  const y = linear([0, max], [H - PAD.bottom, PAD.top])
  const x = band(periods, [PAD.left, W - PAD.right], 0.45)
  const GAP = 2 // surface gap between segments

  return (
    <Figure title={title} note={note}
            legend={<Legend items={series.map((s, i) => ({ label: s.label, color: SERIES[i] }))} />}>
      {node}
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img">
        <Grid ticks={[0, max / 2, max]} y={y}
              format={(t) => `${num(t, tickDecimals(max))}%`} />
        {periods.map((p) => {
          let acc = 0
          return (
            <g key={p}
               onMouseEnter={() => setTip({
                 xPct: (x.center(p) / W) * 100, y: PAD.top + 10, title: p,
                 rows: series.map((s, i) => ({
                   label: s.label, color: SERIES[i],
                   value: `${num(s.values[p], 1)}%`,
                 })),
               })}
               onMouseLeave={() => setTip(null)}>
              {series.map((s, i) => {
                const v = s.values[p] ?? 0
                const top = y(acc + v)
                const h = Math.max(y(acc) - y(acc + v) - GAP, 0)
                acc += v
                return h <= 0 ? null : (
                  <rect key={s.label} x={x.x(p)} y={top} width={x.width} height={h}
                        fill={SERIES[i]} rx="2" />
                )
              })}
            </g>
          )
        })}
        <XLabels values={periods} center={x.center} />
      </svg>
    </Figure>
  )
}

export function StatTile({ label, value, unit = '', sub }) {
  return (
    <div className="rounded-lg border border-ink-200 bg-white px-4 py-3">
      <div className="text-[11px] uppercase tracking-wide text-ink-400 font-medium">{label}</div>
      <div className="mt-1 text-[22px] leading-none font-semibold text-ink-900">
        {value}<span className="text-[14px] font-medium text-ink-500">{unit}</span>
      </div>
      {sub && <div className="mt-1 text-[11.5px] text-ink-500">{sub}</div>}
    </div>
  )
}
