// Report section tree, mirroring the CRISIL "Company Analysis and Financial
// Due Diligence" format (see MOMAI_FDD.pdf table of contents).
//
// `needs` lists the data sources a section can be auto-populated from.
// An empty `needs` means the section is narrative and must be written by hand.

export const SECTIONS = [
  {
    id: 'company-analysis',
    number: '1',
    title: 'Company Analysis',
    page: 6,
    children: [
      { id: 'ca-background',   title: 'Company background',            needs: ['fs', 'mca'] },
      { id: 'ca-positives',    title: 'Key positives',                 needs: ['fs'] },
      { id: 'ca-negatives',    title: 'Key negatives',                 needs: ['fs'] },
      { id: 'ca-risks',        title: 'Key risks',                     needs: ['fs'] },
      { id: 'ca-governance',   title: 'Management and corporate governance', needs: ['fs', 'mca'] },
      { id: 'ca-financials',   title: 'Key financials',                needs: ['fs'] },
    ],
  },
  {
    id: 'fdd',
    number: '2',
    title: 'Financial Due Diligence',
    page: 9,
    children: [
      {
        id: 'fdd-overview',
        title: 'Company Overview',
        children: [
          { id: 'co-business', title: 'Business overview',  needs: ['fs'] },
          { id: 'co-products', title: 'Products',           needs: ['fs'] },
          { id: 'co-board',    title: 'Board of directors',  needs: ['fs', 'mca'] },
        ],
      },
    ],
  },
  {
    id: 'exec-summary',
    number: '3',
    title: 'Executive Summary',
    page: 12,
    children: [
      { id: 'es-findings', title: 'Key Findings', needs: ['fs', 'mca'], count: 5 },
    ],
  },
  {
    id: 'afs',
    number: '4',
    title: 'Analysis of Financial Statements',
    page: 15,
    children: [
      {
        id: 'afs-is',
        title: 'Income Statement Analysis',
        page: 15,
        children: [
          { id: 'is-revenue',      title: 'Revenue analysis',            needs: ['fs'] },
          { id: 'is-customers',    title: 'Top customers',               needs: ['ledger'] },
          { id: 'is-seasonality',  title: 'Seasonality of revenues',     needs: ['ledger'] },
          { id: 'is-rm',           title: 'Raw material cost',           needs: ['fs'] },
          { id: 'is-power',        title: 'Power and fuel cost',         needs: ['fs'] },
          { id: 'is-mfg',          title: 'Manufacturing expenses',      needs: ['fs'] },
          { id: 'is-employee',     title: 'Employee cost',               needs: ['fs'] },
          { id: 'is-promoter',     title: 'Remuneration of promoter',    needs: ['fs', 'mca'] },
          { id: 'is-sga',          title: 'Selling, general and administrative expenses', needs: ['fs'] },
          { id: 'is-ebitda',       title: 'Analysis of EBITDA margin',   needs: ['fs'] },
          { id: 'is-finance',      title: 'Finance charges',             needs: ['fs'] },
          { id: 'is-depreciation', title: 'Depreciation',                needs: ['fs'] },
          { id: 'is-tax',          title: 'Tax rate and net income',     needs: ['fs'] },
        ],
      },
      {
        id: 'afs-bs',
        title: 'Balance Sheet Analysis',
        page: 22,
        children: [
          { id: 'bs-equity',     title: 'Equity share capital',          needs: ['fs'] },
          { id: 'bs-networth',   title: 'Net worth',                     needs: ['fs'] },
          { id: 'bs-buildup',    title: 'Build-up of equity share capital', needs: ['mca'] },
          { id: 'bs-shareholding', title: 'Shareholding structure',      needs: ['mca'] },
          { id: 'bs-borrowings', title: 'Borrowings',                    needs: ['fs', 'mca'] },
          { id: 'bs-fa',         title: 'Fixed assets',                  needs: ['fs'] },
          { id: 'bs-intangibles', title: 'Intangibles',                  needs: ['fs'] },
          { id: 'bs-investments', title: 'Investments',                  needs: ['fs'] },
          { id: 'bs-inventories', title: 'Inventories',                  needs: ['fs'] },
          {
            id: 'bs-debtors',
            title: 'Sundry debtors',
            needs: ['fs'],
            children: [
              { id: 'bs-ageing',      title: 'Ageing analysis of debtors', needs: ['fs'] },
              { id: 'bs-topdebtors',  title: 'Top debtors',                needs: ['ledger'] },
            ],
          },
          { id: 'bs-loans',      title: 'Loans and advances',            needs: ['fs'] },
          { id: 'bs-cash',       title: 'Cash and bank balances',        needs: ['fs', 'bank'] },
          { id: 'bs-securities', title: 'Marketable securities',         needs: ['fs'] },
          { id: 'bs-creditors',  title: 'Creditors',                     needs: ['fs'] },
          { id: 'bs-provisions', title: 'Provisions',                    needs: ['fs'] },
          {
            id: 'bs-other',
            title: 'Other matters',
            children: [
              { id: 'bs-auditors',  title: 'Change in auditors and auditor qualifications', needs: ['fs'] },
              { id: 'bs-contingent', title: 'Commitments, contingencies and litigation',    needs: ['fs'] },
            ],
          },
        ],
      },
    ],
  },
  {
    id: 'appendix',
    number: '5',
    title: 'Appendix',
    page: 32,
    defaultOff: true,
    children: [
      { id: 'ap-kmp',   title: 'Key managerial personnel',  needs: ['mca'] },
      { id: 'ap-loans', title: 'Summary of loan agreements', needs: ['fs', 'mca'] },
      { id: 'ap-fin',   title: 'Summary financials',         needs: ['fs'] },
    ],
  },
]

// --- helpers -------------------------------------------------------------

export function walk(nodes, fn, depth = 0, parent = null) {
  for (const node of nodes) {
    fn(node, depth, parent)
    if (node.children) walk(node.children, fn, depth + 1, node)
  }
}

export function allLeafIds() {
  const ids = []
  walk(SECTIONS, (n) => { if (!n.children) ids.push(n.id) })
  return ids
}

export function defaultSelection() {
  const sel = {}
  walk(SECTIONS, (n, _d, parent) => {
    const off = n.defaultOff || (parent && parent.defaultOff)
    sel[n.id] = !off
    if (n.defaultOff) walk(n.children || [], (c) => { sel[c.id] = false })
  })
  return sel
}

/**
 * How well a section can be filled given the sources imported so far.
 *   auto    - every source it needs is present
 *   partial - some but not all
 *   locked  - needs sources, none present
 *   manual  - narrative, no data source can fill it
 */
export function fillStatus(node, imported) {
  if (!node.needs) return null
  if (node.needs.length === 0) return 'manual'
  const have = node.needs.filter((s) => imported.includes(s))
  if (have.length === node.needs.length) return 'auto'
  if (have.length > 0) return 'partial'
  return 'locked'
}

export function coverage(imported) {
  let total = 0
  let score = 0
  walk(SECTIONS, (n) => {
    if (!n.needs || n.needs.length === 0) return
    total += 1
    const have = n.needs.filter((s) => imported.includes(s)).length
    score += have / n.needs.length
  })
  return total === 0 ? 0 : Math.round((score / total) * 100)
}
