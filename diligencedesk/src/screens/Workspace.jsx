import { useEffect, useMemo, useRef, useState } from 'react'
import { SECTIONS, walk, defaultSelection, fillStatus, coverage } from '../data/sections'
import { SOURCES } from '../data/sources'
import { StatusDot, Chevron, Check, Spinner } from '../components/ui'
import { BarChart, LineChart, StackedBar, StatTile } from '../components/charts'
import AreaAnalysis, { Pill, VerdictDot } from '../components/AreaAnalysis'
import ExecutiveSummary from '../components/ExecutiveSummary'
import { CompanyBackground, GovernanceSummary, BoardTable, BusinessOverview }
  from '../components/CompanyProfile'
import { api } from '../api'

const SOURCE_LABEL = Object.fromEntries(SOURCES.map((s) => [s.id, s.short]))

const STATEMENT_FOR = {
  'afs-is': 'profit_loss',
  'afs-bs': 'balance_sheet',
  'ca-financials': 'profit_loss',
  'ap-fin': 'profit_loss',
}

// What each section shows beyond its commentary. Charts name the concept they
// plot; the data comes from the fact store (facts) or the metrics engine.
// Cross-cutting charts that belong to no single area. Everything else is
// supplied by the section's dashboard area.
const SECTION_RENDER = {
  'ca-financials': { tiles: true },
  'afs-is': {
    chart: { kind: 'stack', title: 'Cost structure as a percentage of sales',
             series: [['common_size.pl.cost_materials', 'Raw materials'],
                      ['common_size.pl.employee_cost', 'Employee cost'],
                      ['common_size.pl.other_expenses', 'Other expenses'],
                      ['common_size.pl.depreciation', 'Depreciation']] },
  },
  'co-products': { chart: { kind: 'segmentMix', title: 'Revenue by business segment' } },
}

const fySort = (a, b) =>
  (parseInt(String(a).replace(/\D/g, ''), 10) || 0) - (parseInt(String(b).replace(/\D/g, ''), 10) || 0)

export default function Workspace({ engagement: initial, onBack }) {
  const [engagement, setEngagement] = useState(initial)
  const [selected, setSelected] = useState(defaultSelection)
  const [collapsed, setCollapsed] = useState({})
  const [hideEmpty, setHideEmpty] = useState(false)
  const [active, setActive] = useState('company-analysis')
  const [facts, setFacts] = useState([])
  const [exceptions, setExceptions] = useState([])
  const [metrics, setMetrics] = useState([])
  const [commentary, setCommentary] = useState([])
  const [dashboard, setDashboard] = useState(null)
  const [profile, setProfile] = useState(null)
  const scrollRef = useRef(null)
  const nodeRefs = useRef({})

  const eid = engagement.id
  const extracting = engagement.status === 'extracting'
  const imported = engagement.imported ?? []
  const pct = engagement.coverage ?? coverage(imported)

  // Poll while the backend is parsing, then pull the results in.
  useEffect(() => {
    if (!eid) return
    let stop = false
    async function tick() {
      try {
        const e = await api.getEngagement(eid)
        if (stop) return
        setEngagement((prev) => ({ ...e, industry: prev.industry ?? e.industry }))
        if (e.status === 'extracting') return setTimeout(tick, 1500)
        const [f, x, m, c, d, pr] = await Promise.all([
          api.getFacts(eid), api.getExceptions(eid),
          api.getMetrics(eid), api.getCommentary(eid), api.getDashboard(eid),
          api.getProfile(eid),
        ])
        if (stop) return
        setFacts(f)
        setExceptions(x)
        setMetrics(m)
        setCommentary(c)
        setDashboard(d)
        setProfile(pr)
      } catch (err) {
        console.error(err)
      }
    }
    tick()
    return () => { stop = true }
  }, [eid])

  const statusOf = useMemo(() => {
    const map = {}
    walk(SECTIONS, (n) => { map[n.id] = fillStatus(n, imported) })
    return map
  }, [imported])

  const counts = useMemo(() => {
    const c = { auto: 0, partial: 0, locked: 0, manual: 0 }
    walk(SECTIONS, (n) => { if (statusOf[n.id]) c[statusOf[n.id]] += 1 })
    return c
  }, [statusOf])

  // facts pivoted into rows per statement: { key, values: { FY24: n, ... } }
  const tables = useMemo(() => {
    const out = {}
    for (const f of facts) {
      const t = (out[f.statement] ??= { periods: new Set(), rows: new Map() })
      if (f.period) t.periods.add(f.period)
      const row = t.rows.get(f.key) ?? { key: f.key, values: {}, page: f.page }
      if (row.values[f.period] === undefined) row.values[f.period] = f.value
      t.rows.set(f.key, row)
    }
    for (const t of Object.values(out)) {
      t.periods = [...t.periods].sort(fySort)
      t.rows = [...t.rows.values()]
    }
    return out
  }, [facts])

  // concept -> [{ period, value }], sorted by financial year
  const byConcept = useMemo(() => {
    const build = (rows, get) => {
      const out = {}
      for (const r of rows) {
        if (!r.concept || r.value == null || !r.period) continue
        ;(out[r.concept] ??= []).push({ period: r.period, value: get(r) })
      }
      for (const k of Object.keys(out)) {
        const seen = new Map()
        for (const p of out[k].sort((a, b) => fySort(a.period, b.period))) seen.set(p.period, p)
        out[k] = [...seen.values()]
      }
      return out
    }
    const labels = {}
    for (const f of facts) if (f.concept && !labels[f.concept]) labels[f.concept] = f.key
    return {
      facts: build(facts, (r) => r.value),
      metrics: build(metrics, (r) => r.value),
      labels,
    }
  }, [facts, metrics])

  const areaFor = dashboard?.by_section ?? {}
  const verdictOf = useMemo(() => {
    const sections = dashboard?.by_section ?? {}
    return Object.fromEntries(
      Object.entries(sections).map(([id, a]) => [id, a.verdict]))
  }, [dashboard])

  const notesFor = useMemo(() => {
    const out = {}
    for (const n of commentary) (out[n.section_id] ??= []).push(n)
    return out
  }, [commentary])

  function toggle(node) {
    const next = { ...selected }
    const value = !selected[node.id]
    next[node.id] = value
    walk(node.children || [], (c) => { next[c.id] = value })
    setSelected(next)
    if (eid) api.patchSection(eid, node.id, { selected: value }).catch(() => {})
  }

  async function patchException(id, status) {
    let note = null
    if (status === 'dismissed' || status === 'explained') {
      note = window.prompt(
        status === 'dismissed'
          ? 'Why is this not a finding? A note is required.'
          : 'Explanation for the report:')
      if (note == null || (status === 'dismissed' && !note.trim())) return
    }
    const saved = await api.patchException(id, { status, note })
    setExceptions((prev) => prev.map((x) => (x.id === id ? { ...x, ...saved } : x)))
  }

  function goTo(id) {
    setActive(id)
    nodeRefs.current[id]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const onScroll = () => {
      let best = null, bestTop = Infinity
      for (const [id, node] of Object.entries(nodeRefs.current)) {
        if (!node) continue
        const top = node.getBoundingClientRect().top - el.getBoundingClientRect().top
        if (top <= 80 && Math.abs(top) < bestTop) { bestTop = Math.abs(top); best = id }
      }
      if (best) setActive(best)
    }
    el.addEventListener('scroll', onScroll, { passive: true })
    return () => el.removeEventListener('scroll', onScroll)
  }, [])

  const visible = (node) => !hideEmpty || statusOf[node.id] !== 'locked'

  return (
    <div className="h-full flex flex-col">
      <header className="h-14 bg-ink-900 flex items-center px-5 shrink-0">
        <button onClick={onBack} className="text-ink-400 hover:text-white text-sm mr-4">←</button>
        <span className="text-white font-semibold tracking-tight">DiligenceDesk</span>
        {extracting && (
          <span className="ml-4 flex items-center gap-2 text-[13px] text-amber-300">
            <Spinner className="w-3.5 h-3.5" /> Extracting financial statements…
          </span>
        )}
        {!extracting && facts.length > 0 && (
          <span className="ml-4 text-[13px] text-ink-400">
            {facts.length} facts · {exceptions.length} exceptions
          </span>
        )}
        <div className="ml-auto flex items-center gap-2">
          <button className="h-8 px-3 rounded-lg text-sm text-ink-200 hover:bg-ink-800">
            Preview report
          </button>
          <button className="h-8 px-3.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium">
            Export
          </button>
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside className="w-[340px] shrink-0 border-r border-ink-200 bg-white flex flex-col">
          <div className="px-4 py-3.5 border-b border-ink-100">
            <div className="flex items-center gap-2">
              <div className="text-sm font-semibold text-ink-900 truncate">{engagement.name}</div>
              {engagement.sample && (
                <span className="shrink-0 text-[10px] font-medium uppercase tracking-wide
                                 text-amber-700 bg-amber-100 rounded px-1.5 py-0.5">Sample</span>
              )}
            </div>
            <div className="text-xs text-ink-400 mt-0.5">
              {engagement.industry || 'Industry not set'}
            </div>
            <div className="mt-2.5 flex items-center gap-2">
              <div className="flex-1 h-1 rounded-full bg-ink-100 overflow-hidden">
                <div className="h-full bg-brand-500 rounded-full" style={{ width: `${pct}%` }} />
              </div>
              <span className="text-[11px] tabular-nums text-ink-500">{pct}%</span>
            </div>
          </div>

          <div className="px-4 py-2 border-b border-ink-100 flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-wide text-ink-400 font-medium">
              Report sections
            </span>
            <label className="flex items-center gap-1.5 text-[11px] text-ink-500 cursor-pointer">
              <input type="checkbox" className="accent-brand-600 w-3 h-3"
                     checked={hideEmpty} onChange={(e) => setHideEmpty(e.target.checked)} />
              Hide empty
            </label>
          </div>

          <nav className="flex-1 overflow-y-auto py-2">
            <Tree nodes={SECTIONS} depth={0} selected={selected} statusOf={statusOf}
                  verdictOf={verdictOf} collapsed={collapsed} setCollapsed={setCollapsed}
                  toggle={toggle} goTo={goTo} active={active} visible={visible} />
          </nav>

          <div className="px-4 py-3 border-t border-ink-100 space-y-1.5">
            <div className="flex items-center gap-3 text-[11px] text-ink-500">
              {['Favourable', 'Mixed', 'Concern', 'Review'].map((v) => (
                <span key={v} className="flex items-center gap-1.5">
                  <VerdictDot verdict={v} />
                  <span className="tabular-nums">{dashboard?.counts?.[v] ?? 0}</span>
                </span>
              ))}
              <span className="text-ink-400">verdict</span>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-ink-500">
              <Legend status="auto" n={counts.auto} label="auto" />
              <Legend status="locked" n={counts.locked} label="locked" />
              <Legend status="manual" n={counts.manual} label="manual" />
            </div>
          </div>
        </aside>

        <main ref={scrollRef} className="flex-1 overflow-y-auto">
          <div className="max-w-3xl mx-auto px-10 py-10">
            {SECTIONS.map((top) => selected[top.id] && (
              <SectionBlock key={top.id} node={top} depth={0} selected={selected}
                            statusOf={statusOf} imported={imported} nodeRefs={nodeRefs}
                            tables={tables} exceptions={exceptions} extracting={extracting}
                            byConcept={byConcept} notesFor={notesFor} eid={eid}
                            onException={patchException} areaFor={areaFor}
                            dashboard={dashboard} onOpenSection={goTo} profile={profile} />
            ))}
            <div className="h-40" />
          </div>
        </main>
      </div>
    </div>
  )
}

function Legend({ status, n, label }) {
  return (
    <span className="flex items-center gap-1.5">
      <StatusDot status={status} /><span className="tabular-nums">{n}</span>
      <span className="text-ink-400">{label}</span>
    </span>
  )
}

function Tree({ nodes, depth, selected, statusOf, verdictOf, collapsed, setCollapsed,
                toggle, goTo, active, visible }) {
  return (
    <ul>
      {nodes.filter(visible).map((node) => {
        const hasKids = !!node.children?.length
        const isOpen = !collapsed[node.id]
        const on = selected[node.id]
        return (
          <li key={node.id}>
            <div className={[
                  'group flex items-center gap-1.5 pr-3 py-[5px] cursor-pointer',
                  active === node.id ? 'bg-brand-50' : 'hover:bg-ink-50'].join(' ')}
                 style={{ paddingLeft: 10 + depth * 14 }}>
              <input type="checkbox" checked={on} onChange={() => toggle(node)}
                     onClick={(e) => e.stopPropagation()}
                     className="accent-brand-600 w-3.5 h-3.5 shrink-0" />
              {hasKids ? (
                <button onClick={(e) => { e.stopPropagation()
                          setCollapsed((c) => ({ ...c, [node.id]: !c[node.id] })) }}
                        className="text-ink-300 hover:text-ink-600 shrink-0">
                  <Chevron open={isOpen} className="w-3 h-3" />
                </button>
              ) : <span className="w-3 shrink-0" />}
              <span onClick={() => goTo(node.id)} className={[
                    'flex-1 truncate text-[13px] leading-snug',
                    depth === 0 ? 'font-semibold text-ink-900' : '',
                    depth === 1 ? 'font-medium text-ink-800' : '',
                    depth >= 2 ? 'text-ink-600' : '',
                    !on ? 'opacity-40' : ''].join(' ')}>
                {node.number ? `${node.number}. ` : ''}{node.title}
              </span>
              {verdictOf[node.id]
                ? <VerdictDot verdict={verdictOf[node.id]} />
                : <StatusDot status={statusOf[node.id]} />}
            </div>
            {hasKids && isOpen && (
              <Tree nodes={node.children} depth={depth + 1} selected={selected}
                    statusOf={statusOf} verdictOf={verdictOf} collapsed={collapsed}
                    setCollapsed={setCollapsed} toggle={toggle} goTo={goTo}
                    active={active} visible={visible} />
            )}
          </li>
        )
      })}
    </ul>
  )
}

function SectionBlock({ node, depth, selected, statusOf, imported, nodeRefs,
                        tables, exceptions, extracting, byConcept, notesFor, eid, onException,
                        areaFor, dashboard, onOpenSection, profile }) {
  const headCls = {
    0: 'text-[22px] font-semibold tracking-tight text-ink-900 mt-12 first:mt-0 pb-2 border-b border-ink-200',
    1: 'text-[17px] font-semibold text-ink-900 mt-8',
    2: 'text-[14px] font-semibold text-ink-800 mt-6',
    3: 'text-[13px] font-semibold text-ink-700 mt-5',
  }[Math.min(depth, 3)]
  const Heading = depth === 0 ? 'h1' : depth === 1 ? 'h2' : 'h3'

  return (
    <section ref={(el) => { nodeRefs.current[node.id] = el }} className="scroll-mt-6">
      <Heading className={`${headCls} flex items-center gap-2.5`}>
        <span>{node.number ? `${node.number}. ` : ''}{node.title}</span>
        <Pill verdict={areaFor[node.id]?.verdict} />
      </Heading>
      <Body node={node} status={statusOf[node.id]} imported={imported}
            tables={tables} exceptions={exceptions} extracting={extracting}
            byConcept={byConcept} notes={notesFor[node.id] ?? []}
            eid={eid} onException={onException} area={areaFor[node.id]}
            dashboard={dashboard} onOpenSection={onOpenSection} profile={profile} />
      {node.children?.filter((c) => selected[c.id]).map((c) => (
        <SectionBlock key={c.id} node={c} depth={depth + 1} selected={selected}
                      statusOf={statusOf} imported={imported} nodeRefs={nodeRefs}
                      tables={tables} exceptions={exceptions} extracting={extracting}
                      byConcept={byConcept} notesFor={notesFor} eid={eid}
                      onException={onException} areaFor={areaFor}
                      dashboard={dashboard} onOpenSection={onOpenSection} profile={profile} />
      ))}
    </section>
  )
}

function fmt(n) {
  if (n === undefined || n === null) return '—'
  return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function FactTable({ table, limit }) {
  const rows = limit ? table.rows.slice(0, limit) : table.rows
  return (
    <div className="mt-2 rounded-lg border border-ink-200 bg-white overflow-hidden">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="bg-ink-50 text-ink-500">
            <th className="text-left font-medium px-3 py-2">Particulars</th>
            {table.periods.map((p) => (
              <th key={p} className="text-right font-medium px-3 py-2 tabular-nums w-24">{p}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.key + i} className="border-t border-ink-100">
              <td className="px-3 py-1.5 text-ink-800">{r.key}</td>
              {table.periods.map((p) => (
                <td key={p} className="px-3 py-1.5 text-right tabular-nums text-ink-700">
                  {fmt(r.values[p])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="px-3 py-1.5 bg-ink-50 text-[11px] text-ink-400 border-t border-ink-100">
        ₹ crore · extracted from the filed statements · page {rows[0]?.page ?? '—'}
      </div>
    </div>
  )
}

/** Saves on blur, so what a reviewer types survives navigating away. */
function NarrativeBox({ eid, sectionId }) {
  const [text, setText] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (!eid) return
    api.getSections(eid)
      .then((rows) => setText(rows.find((r) => r.section_id === sectionId)?.body ?? ''))
      .catch(() => {})
  }, [eid, sectionId])

  return (
    <div className="mt-2.5">
      <textarea rows={4} value={text}
        onChange={(e) => { setText(e.target.value); setSaved(false) }}
        onBlur={() => {
          if (!eid) return
          api.patchSection(eid, sectionId, { body: text })
            .then(() => setSaved(true)).catch(() => {})
        }}
        placeholder="Write this section — no data source can fill it."
        className="w-full rounded-lg border border-ink-200 bg-white p-3 text-[13px] text-ink-900
                   placeholder:text-ink-300 outline-none resize-y
                   focus:border-brand-500 focus:ring-3 focus:ring-brand-100" />
      {saved && <div className="mt-1 text-[11px] text-emerald-600">Saved</div>}
    </div>
  )
}

/** The underlying numbers, collapsed by default — the analysis leads, and the
 *  data is there when a reviewer wants to check it. */
function DataToggle({ table, limit }) {
  const [open, setOpen] = useState(false)
  const rows = limit ? Math.min(limit, table.rows.length) : table.rows.length
  return (
    <div className="mt-3">
      <button
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 text-[12px] font-medium
                   text-ink-500 hover:text-ink-900 rounded-md px-2 py-1 -ml-2
                   hover:bg-ink-100 transition">
        <Chevron open={open} className="w-3 h-3" />
        {open ? 'Hide data' : `View data (${rows} line${rows === 1 ? '' : 's'})`}
      </button>
      {open && <FactTable table={table} limit={limit} />}
    </div>
  )
}

function Commentary({ notes }) {
  if (!notes.length) return null
  return (
    <div className="mt-3 space-y-1.5">
      {notes.map((n) => (
        <p key={n.id} className="flex gap-2 text-[13.5px] leading-relaxed text-ink-800">
          <span className="mt-[7px] w-1 h-1 rounded-full bg-ink-400 shrink-0" />
          <span>{n.text}</span>
        </p>
      ))}
    </div>
  )
}

function Chart({ spec, byConcept }) {
  if (!spec) return null
  const note = 'Computed from the extracted statements; every figure traces to a source page.'

  if (spec.kind === 'bar') {
    const data = byConcept.facts[spec.concept] ?? []
    if (data.length < 2) return null
    return <BarChart data={data} title={spec.title} note={note} unit={spec.unit} />
  }

  if (spec.kind === 'line') {
    const raw = spec.series
      .map(([concept, label]) => ({ label, points: byConcept.metrics[concept] ?? [] }))
      .filter((s) => s.points.length >= 2)
    if (!raw.length) return null
    // share one x-axis across series so the periods line up
    const periods = [...new Set(raw.flatMap((s) => s.points.map((p) => p.period)))]
      .sort(fySort)
    const series = raw.map((s) => ({
      label: s.label,
      points: periods.map((p) => ({
        period: p, value: s.points.find((q) => q.period === p)?.value ?? 0,
      })),
    }))
    return <LineChart series={series} title={spec.title} note={note}
                      unit={spec.unit} decimals={spec.decimals ?? 1} />
  }

  if (spec.kind === 'segmentMix') {
    // Series are whatever segments the company reports, discovered from the
    // facts rather than hard-coded.
    const keys = Object.keys(byConcept.metrics)
      .filter((c) => c.startsWith('share.'))
      .sort((a, b) => {
        const last = (c) => byConcept.metrics[c].at(-1)?.value ?? 0
        return last(b) - last(a)
      })
    if (!keys.length) return null
    const label = (c) => {
      const slug = c.slice('share.'.length)
      return byConcept.labels[`segment.revenue.${slug}`] ?? slug.replace(/_/g, ' ')
    }
    // Past four slots the palette is not safe, so the tail folds into Other.
    const head = keys.slice(0, 3)
    const tail = keys.slice(3)
    const periods = [...new Set(head.flatMap((c) => byConcept.metrics[c].map((p) => p.period)))]
      .sort(fySort)
    const at = (c, p) => byConcept.metrics[c]?.find((q) => q.period === p)?.value ?? 0
    const series = head.map((c) => ({
      label: label(c),
      values: Object.fromEntries(periods.map((p) => [p, at(c, p)])),
    }))
    if (tail.length) {
      series.push({
        label: 'Other segments',
        values: Object.fromEntries(periods.map((p) => [
          p, tail.reduce((a, c) => a + at(c, p), 0)])),
      })
    }
    return <StackedBar periods={periods} series={series} title={spec.title}
                       note="Share of total segment revenue, from the segment reporting note." />
  }

  if (spec.kind === 'stack') {
    const raw = spec.series
      .map(([concept, label]) => ({ label, points: byConcept.metrics[concept] ?? [] }))
      .filter((s) => s.points.length)
    if (!raw.length) return null
    const periods = [...new Set(raw.flatMap((s) => s.points.map((p) => p.period)))].sort(fySort)
    const series = raw.map((s) => ({
      label: s.label,
      values: Object.fromEntries(periods.map((p) => [
        p, s.points.find((q) => q.period === p)?.value ?? 0])),
    }))
    return <StackedBar periods={periods} series={series} title={spec.title}
                          note={`${note} Remainder to 100% is other operating costs and margin.`} />
  }
  return null
}

function Tiles({ byConcept }) {
  const last = (src, c) => {
    const rows = byConcept[src][c]
    return rows?.length ? rows[rows.length - 1] : null
  }
  const rev = last('facts', 'pl.revenue')
  const ebitda = last('metrics', 'margin.ebitda')
  const net = last('metrics', 'debt.net')
  const cagr = last('metrics', 'growth.revenue.cagr')
  if (!rev && !ebitda) return null
  const money = (v) => v.toLocaleString('en-IN', { maximumFractionDigits: 0 })
  return (
    <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
      {rev && <StatTile label={`Revenue ${rev.period}`} value={money(rev.value)} unit=" cr"
                        sub={cagr ? `${cagr.value.toFixed(1)}% CAGR` : null} />}
      {ebitda && <StatTile label={`EBITDA margin ${ebitda.period}`}
                           value={ebitda.value.toFixed(1)} unit="%" />}
      {net && <StatTile label={net.value < 0 ? 'Net cash' : 'Net debt'}
                        value={money(Math.abs(net.value))} unit=" cr"
                        sub={`as at ${net.period}`} />}
    </div>
  )
}

function Body({ node, status, imported, tables, exceptions, extracting, byConcept,
                notes, eid, onException, area, dashboard, onOpenSection, profile }) {
  const spec = SECTION_RENDER[node.id]
  const isExecSummary = node.id === 'exec-summary'
  const QUALITATIVE = {
    'ca-background': CompanyBackground,
    'ca-governance': GovernanceSummary,
    'co-board': BoardTable,
    'co-business': BusinessOverview,
  }
  const Qualitative = QUALITATIVE[node.id]
  const hasProfile = Qualitative && (
    node.id === 'co-board' ? profile?.directors?.length
      : node.id === 'co-business' ? profile?.company?.business_overview
      : profile?.company)
  // Grouping nodes normally render a heading only — unless they now carry a
  // roll-up area, the executive summary, or a cross-cutting chart.
  const hasOwnContent = spec || area || isExecSummary || hasProfile
    || notes.length || STATEMENT_FOR[node.id]
  if (node.children?.length && !hasOwnContent) return null

  if (extracting) {
    return (
      <div className="mt-2.5 rounded-lg border border-ink-200 bg-white p-4
                      flex items-center gap-2 text-[13px] text-ink-500">
        <Spinner className="w-4 h-4 text-brand-500" /> Extracting…
      </div>
    )
  }

  if (isExecSummary) {
    return <ExecutiveSummary data={dashboard} onOpenSection={onOpenSection}
                             exceptions={exceptions} />
  }

  if (hasProfile) {
    return (
      <>
        <Qualitative profile={profile} />
        {(node.id === 'ca-background' || node.id === 'co-business')
          && <NarrativeBox eid={eid} sectionId={node.id} />}
      </>
    )
  }

  // Key Findings — real exceptions from the checks engine
  if (node.id === 'es-findings' && exceptions.length > 0) {
    return (
      <div className="mt-3 space-y-2">
        {exceptions.map((x) => (
          <div key={x.id} className="rounded-lg border border-ink-200 bg-white p-3.5">
            <div className="flex items-start gap-2">
              <span className={[
                'mt-1 w-1.5 h-1.5 rounded-full shrink-0',
                x.verdict === 'blocked' ? 'bg-ink-400'
                  : x.severity === 'high' ? 'bg-red-500'
                  : x.severity === 'medium' ? 'bg-amber-400' : 'bg-ink-300'].join(' ')} />
              <div className="min-w-0">
                <div className="text-[13px] font-medium text-ink-900">
                  {x.verdict === 'blocked' && (
                    <span className="mr-1.5 align-middle text-[10px] font-semibold uppercase
                                     tracking-wide text-ink-500 bg-ink-100 ring-1 ring-ink-200
                                     rounded px-1.5 py-0.5">could not run</span>
                  )}
                  {x.title}
                </div>
                <div className="text-[12.5px] text-ink-500 mt-0.5">{x.detail}</div>
                {x.note && (
                  <div className="mt-1.5 text-[12px] text-ink-600 border-l-2 border-ink-200 pl-2">
                    {x.note}
                  </div>
                )}
                <div className="mt-2 flex items-center gap-2">
                  {[['accepted', 'Accept'], ['explained', 'Explain'], ['dismissed', 'Dismiss']]
                    .map(([value, label]) => (
                    <button key={value} onClick={() => onException(x.id, value)}
                            className={[
                              'text-[11px] px-2 py-0.5 rounded border',
                              x.status === value
                                ? 'border-brand-500 bg-brand-50 text-brand-700 font-medium'
                                : 'border-ink-200 text-ink-600 hover:bg-ink-50'].join(' ')}>
                      {label}
                    </button>
                  ))}
                  {x.status !== 'open' && (
                    <span className="text-[11px] text-ink-400">{x.status}</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    )
  }

  const table = tables[STATEMENT_FOR[node.id]]
  if (area || spec || notes.length || table?.rows?.length) {
    return (
      <>
        {/* An area's trend bullets already say what the commentary sentence
            says, so only one of the two is shown. */}
        {!area && <Commentary notes={notes} />}
        {spec?.tiles && <Tiles byConcept={byConcept} />}
        <Chart spec={spec?.chart} byConcept={byConcept} />
        <AreaAnalysis area={area} />
        {table?.rows?.length ? (
          <DataToggle table={table} limit={node.id === 'ca-financials' ? 8 : undefined} />
        ) : null}
      </>
    )
  }

  if (status === 'auto') {
    const from = node.needs.map((s) => SOURCE_LABEL[s]).join(' + ')
    return (
      <div className="mt-2.5 rounded-lg border border-ink-200 bg-white p-4">
        <div className="flex items-center gap-1.5 text-xs text-emerald-700 font-medium">
          <Check className="w-3.5 h-3.5" /> Backed by {from} — no renderer for this section yet
        </div>
      </div>
    )
  }
  if (status === 'partial') {
    const missing = node.needs.filter((s) => !imported.includes(s)).map((s) => SOURCE_LABEL[s])
    return (
      <div className="mt-2.5 rounded-lg border border-amber-200 bg-amber-50/60 p-4">
        <div className="text-xs font-medium text-amber-800">Partially filled — needs review</div>
        <p className="mt-1 text-[13px] text-amber-900/70">
          Import {missing.join(' and ')} to complete this section.
        </p>
      </div>
    )
  }
  if (status === 'locked') {
    const need = node.needs.map((s) => SOURCE_LABEL[s]).join(' or ')
    return (
      <div className="mt-2.5 rounded-lg border border-dashed border-ink-200 bg-ink-100/40 p-4">
        <div className="text-xs font-medium text-ink-500">No data source imported</div>
        <p className="mt-1 text-[13px] text-ink-400">Needs {need}.</p>
      </div>
    )
  }
  if (status === 'manual') {
    return <NarrativeBox eid={eid} sectionId={node.id} />
  }
  return null
}
