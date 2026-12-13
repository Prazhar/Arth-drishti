import { StatTile } from './charts'
import { Pill } from './AreaAnalysis'

/**
 * The overview that opens the report: how the areas scored, the headline
 * movement, the key indicators and the scorecard. Everything below the
 * scorecard lives in the section it belongs to.
 */
export default function ExecutiveSummary({ data, onOpenSection, exceptions = [] }) {
  if (!data) return null
  const { counts, summary, kpis, areas, unavailable = [] } = data
  // If the core statements were never located, say so instead of presenting
  // empty sections as though the company simply had nothing to report.
  const incomplete = exceptions.find((x) => x.rule_id === 'extraction_incomplete')
  const blocked = exceptions.filter((x) => x.verdict === 'blocked').length

  const fmtDelta = (k) => {
    if (k.delta == null) return null
    if (k.unit === '%') return `${k.delta >= 0 ? '+' : ''}${k.delta.toFixed(1)} pts`
    if (k.unit === 'x') return `${k.delta >= 0 ? '+' : ''}${k.delta.toFixed(2)}x`
    return `${k.delta_pct >= 0 ? '+' : ''}${k.delta_pct.toFixed(1)}%`
  }

  return (
    <div className="mt-3">
      {incomplete && (
        <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 p-4">
          <div className="text-[13px] font-semibold text-amber-900">{incomplete.title}</div>
          <p className="mt-1 text-[13px] text-amber-900/80">{incomplete.detail}</p>
          <p className="mt-2 text-[12px] text-amber-900/60">
            Figures below are incomplete and should not be relied on.
          </p>
        </div>
      )}

      <div className="rounded-xl border border-ink-200 bg-white p-5">
        <div className="flex flex-wrap gap-x-4 gap-y-2">
          {Object.entries(counts).map(([verdict, n]) => (
            n > 0 && (
              <span key={verdict} className="flex items-center gap-1.5">
                <Pill verdict={verdict} />
                <span className="text-[13px] font-semibold text-ink-900 tabular-nums">{n}</span>
              </span>
            )
          ))}
        </div>
        {summary && (
          <p className="mt-3 text-[13.5px] leading-relaxed text-ink-700">{summary}</p>
        )}
        {blocked > 0 && (
          <p className="mt-2 text-[12px] text-ink-500">
            {blocked} check{blocked === 1 ? '' : 's'} could not run because an input was
            never extracted — see Key Findings.
          </p>
        )}
      </div>

      <h3 className="mt-6 text-[14px] font-semibold text-ink-800">Key indicators</h3>
      <div className="mt-2.5 grid grid-cols-2 lg:grid-cols-3 gap-2.5">
        {kpis.map((k) => (
          <StatTile key={k.concept} label={`${k.label} · ${k.period}`} value={k.display}
                    sub={k.delta == null ? null : (
                      <span className={k.good ? 'text-emerald-600' : 'text-red-600'}>
                        {k.good ? '▲' : '▼'} {fmtDelta(k)} vs {k.prior_period}
                      </span>
                    )} />
        ))}
      </div>

      <h3 className="mt-6 text-[14px] font-semibold text-ink-800">Area scorecard</h3>
      <div className="mt-2.5 rounded-xl border border-ink-200 bg-white overflow-hidden">
        {areas.map((a, i) => (
          <button key={a.id}
                  onClick={() => a.section_id && onOpenSection?.(a.section_id)}
                  disabled={!a.section_id}
                  className={[
                    'w-full flex items-center gap-3 px-4 py-2 text-left transition',
                    a.section_id ? 'hover:bg-ink-50' : 'cursor-default',
                    i ? 'border-t border-ink-100' : ''].join(' ')}>
            <span className={`flex-1 text-[13px] ${a.section_id ? 'text-ink-800' : 'text-ink-400'}`}>
              {a.title}
            </span>
            <Pill verdict={a.verdict} />
          </button>
        ))}
      </div>

      {unavailable.length > 0 && (
        <p className="mt-2.5 text-[12px] text-ink-400">
          Not assessed: {unavailable.join(', ')} — the underlying statement is not extracted yet.
        </p>
      )}
    </div>
  )
}
