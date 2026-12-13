/** The qualitative sections, read out of the annual report rather than MCA. */

function Facts({ rows }) {
  const present = rows.filter(([, v]) => v !== undefined && v !== null && v !== '')
  if (!present.length) return null
  return (
    <dl className="mt-3 rounded-lg border border-ink-200 bg-white divide-y divide-ink-100">
      {present.map(([label, value]) => (
        <div key={label} className="flex gap-4 px-4 py-2">
          <dt className="w-44 shrink-0 text-[12.5px] text-ink-500">{label}</dt>
          <dd className="text-[13px] text-ink-900">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export function CompanyBackground({ profile }) {
  const c = profile?.company
  if (!c) return null
  const incorporated = c.incorporated
    ? `${Math.round(c.incorporated)}${c.state ? `, ${c.state}` : ''}`
    : null
  return (
    <>
      <Facts rows={[
        ['CIN', c.cin],
        ['Incorporated', incorporated],
        ['Constitution', [c.listing, c.company_type].filter(Boolean).join(' ')],
        ['Registered office', c.registered_office],
        ['Website', c.website],
        ['Statutory auditor', c.auditor],
      ]} />
      {c.source_pages && (
        <p className="mt-2 text-[11.5px] text-ink-400">
          Read from the annual report — {c.source_pages}.
        </p>
      )}
      <p className="mt-2 text-[12.5px] text-ink-500">
        The business description itself sits in the report's opening spreads, which are
        multi-column and do not extract as readable prose. Write it below, or take it
        from the pages named above.
      </p>
    </>
  )
}

export function GovernanceSummary({ profile }) {
  const g = profile?.governance
  if (!g) return null
  return (
    <>
      <Facts rows={[
        ['Directors on the board', g.board_size ? Math.round(g.board_size) : null],
        ['Board meetings held', g.board_meetings ? Math.round(g.board_meetings) : null],
        ['Statutory auditor', profile.company?.auditor],
      ]} />
      {g.excerpt && (
        <blockquote className="mt-3 rounded-lg border border-ink-200 bg-white p-4
                               text-[13px] leading-relaxed text-ink-700">
          {g.excerpt}
          <footer className="mt-2 text-[11.5px] text-ink-400">
            Excerpt from the Report on Corporate Governance.
          </footer>
        </blockquote>
      )}
    </>
  )
}

export function BoardTable({ profile }) {
  const directors = profile?.directors ?? []
  if (!directors.length) return null
  return (
    <div className="mt-3 rounded-lg border border-ink-200 bg-white overflow-hidden">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="bg-ink-50 text-ink-500">
            <th className="text-left font-medium px-3 py-2">Name</th>
            <th className="text-right font-medium px-3 py-2 w-16">Age</th>
            <th className="text-right font-medium px-3 py-2 w-32">DIN</th>
          </tr>
        </thead>
        <tbody>
          {directors.map((d) => (
            <tr key={d.din} className="border-t border-ink-100">
              <td className="px-3 py-1.5 text-ink-800">{d.name}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-ink-700">
                {d.age ? Math.round(d.age) : '—'}
              </td>
              <td className="px-3 py-1.5 text-right tabular-nums text-ink-500">{d.din}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="px-3 py-1.5 bg-ink-50 text-[11px] text-ink-400 border-t border-ink-100">
        {directors.length} directors, from the latest annual report. DINs are verifiable
        against the MCA register.
      </div>
    </div>
  )
}


export function BusinessOverview({ profile }) {
  const overview = profile?.company?.business_overview
  const products = profile?.products ?? []
  if (!overview && !products.length) return null
  const total = products.reduce((a, p) => a + (p.revenue ?? 0), 0)
  const money = (v) => v.toLocaleString('en-IN', { maximumFractionDigits: 0 })

  return (
    <>
      {overview && (
        <p className="mt-3 text-[13.5px] leading-relaxed text-ink-800">{overview}</p>
      )}

      {products.length > 0 && (
        <div className="mt-3 rounded-lg border border-ink-200 bg-white overflow-hidden">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="bg-ink-50 text-ink-500">
                <th className="text-left font-medium px-3 py-2">Business line</th>
                <th className="text-left font-medium px-3 py-2">Product</th>
                <th className="text-right font-medium px-3 py-2 w-24">Revenue</th>
                <th className="text-right font-medium px-3 py-2 w-16">Share</th>
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <tr key={p.name} className="border-t border-ink-100 align-top">
                  <td className="px-3 py-1.5 text-ink-500">{p.category ?? '—'}</td>
                  <td className="px-3 py-1.5 text-ink-800">
                    {p.name}
                    {p.includes && (
                      <span className="block text-[11.5px] text-ink-400">{p.includes}</span>
                    )}
                  </td>
                  <td className="px-3 py-1.5 text-right tabular-nums text-ink-700">
                    {p.revenue != null ? money(p.revenue) : '—'}
                  </td>
                  <td className="px-3 py-1.5 text-right tabular-nums text-ink-500">
                    {total && p.revenue ? `${(p.revenue / total * 100).toFixed(0)}%` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="px-3 py-1.5 bg-ink-50 text-[11px] text-ink-400 border-t border-ink-100">
            Rs crore · from the revenue-by-product note; the lines sum to {money(total)},
            the gross revenue reported.
          </div>
        </div>
      )}
    </>
  )
}
