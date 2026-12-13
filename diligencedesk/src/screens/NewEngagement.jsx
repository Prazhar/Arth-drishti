import { useRef, useState } from 'react'
import { SOURCES, INDUSTRIES } from '../data/sources'
import { coverage } from '../data/sections'
import { Check, Spinner, Field, inputCls } from '../components/ui'
import { api } from '../api'

// Lets you jump straight to the workspace while the import flow is still
// placeholder. Remove once the real pipeline is wired up.
const SAMPLE_ENGAGEMENT = {
  name: 'Momai Apparels Ltd',
  industry: 'Textiles & Apparel',
  imported: ['mca', 'fs'],
  documents: {},
  sample: true,
}

export default function NewEngagement({ onCreate }) {
  const [name, setName] = useState('')
  const [industry, setIndustry] = useState('')
  const [imports, setImports] = useState({})   // id -> { label, description }
  const [busy, setBusy] = useState(null)
  const fileRefs = useRef({})

  const importedIds = Object.keys(imports)
  const pct = coverage(importedIds)

  // "Other" uploads are useless to a reviewer without a description, so the
  // engagement cannot be created until every one of them is described.
  const missingDescription = SOURCES
    .filter((s) => s.requiresDescription && imports[s.id])
    .some((s) => !imports[s.id].description?.trim())

  const canCreate = name.trim() && importedIds.length > 0 && !missingDescription
  const [submitting, setSubmitting] = useState(null)
  const [error, setError] = useState(null)

  async function submit() {
    setError(null)
    try {
      setSubmitting('Creating engagement')
      const eng = await api.createEngagement(name.trim(), industry)

      for (const [sourceId, entry] of Object.entries(imports)) {
        if (entry.files?.length) {
          setSubmitting(`Uploading ${entry.label}`)
          // Large files bypass the API: Cloud Run rejects bodies over 32 MiB.
          const big = [...entry.files].filter((f) => f.size > api.DIRECT_UPLOAD_OVER)
          const small = [...entry.files].filter((f) => f.size <= api.DIRECT_UPLOAD_OVER)
          for (const file of big) {
            setSubmitting(`Uploading ${file.name}`)
            await api.uploadDirect(eng.id, sourceId, file, entry.description)
          }
          if (small.length) {
            await api.uploadDocuments(eng.id, sourceId, small, entry.description)
          }
        } else {
          await api.connectSource(eng.id, sourceId)
        }
      }

      setSubmitting('Starting extraction')
      await api.startExtraction(eng.id)
      onCreate({ ...eng, industry })
    } catch (e) {
      setError(String(e.message || e))
    } finally {
      setSubmitting(null)
    }
  }

  function fetchSource(src) {
    setBusy(src.id)
    setTimeout(() => {
      setBusy(null)
      setImports((prev) => ({
        ...prev,
        [src.id]: { label: src.id === 'mca' ? '7 forms fetched' : 'Connected' },
      }))
    }, 900)
  }

  function onFiles(src, fileList) {
    const files = Array.from(fileList || [])
    if (!files.length) return
    setImports((prev) => ({
      ...prev,
      [src.id]: {
        ...prev[src.id],
        label: files.length === 1 ? files[0].name : `${files.length} files`,
        files,
      },
    }))
  }

  function setDescription(id, description) {
    setImports((prev) => ({ ...prev, [id]: { ...prev[id], description } }))
  }

  function removeImport(id) {
    setImports((prev) => {
      const next = { ...prev }
      delete next[id]
      return next
    })
  }

  return (
    <div className="min-h-full bg-ink-50">
      <header className="h-14 bg-ink-900 flex items-center px-6">
        <span className="text-white font-semibold tracking-tight">DiligenceDesk</span>
        <span className="ml-3 text-ink-400 text-sm">Financial Due Diligence</span>
      </header>

      <main className="max-w-5xl mx-auto px-6 py-10">
        <h1 className="text-[28px] leading-tight font-semibold tracking-tight text-ink-900">
          Start a new due diligence
        </h1>
        <p className="mt-1.5 text-[15px] text-ink-500">
          Name the company, choose its industry and import its data.
        </p>

        {/* ---- identity ---- */}
        <section className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-5">
          <Field label="Company name">
            <input
              className={inputCls}
              placeholder="Enter company name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>

          <Field label="Industry type">
            <select
              className={inputCls}
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
            >
              <option value="">Select industry</option>
              {INDUSTRIES.map((i) => <option key={i} value={i}>{i}</option>)}
            </select>
          </Field>
        </section>

        {/* ---- import ---- */}
        <section className="mt-10">
          <h2 className="text-[15px] font-semibold text-ink-900">Import data</h2>
          <p className="mt-1 text-[13px] text-ink-500">
            One source is enough to start — a single set of financials will do.
            Everything else can be added later, and sections that depend on it
            stay marked as outstanding.
          </p>
          <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 items-start">
            {SOURCES.map((src) => {
              const imported = imports[src.id]
              const loading = busy === src.id
              const needsDesc = src.requiresDescription && imported && !imported.description?.trim()
              return (
                <div
                  key={src.id}
                  className={[
                    'relative rounded-xl border p-4 text-left transition',
                    needsDesc
                      ? 'border-amber-300 bg-amber-50/50'
                      : imported
                        ? 'border-emerald-300 bg-emerald-50/50'
                        : src.available
                          ? 'border-ink-200 bg-white hover:border-brand-500 hover:shadow-sm'
                          : 'border-dashed border-ink-200 bg-ink-100/40',
                  ].join(' ')}
                >
                  <div className="flex items-start gap-2">
                    <span className={[
                      'mt-1 w-2 h-2 rounded-full shrink-0',
                      needsDesc ? 'bg-amber-400'
                        : imported ? 'bg-emerald-500'
                        : src.available ? 'bg-brand-500' : 'bg-ink-300',
                    ].join(' ')} />
                    <div className="min-w-0 flex-1">
                      <div className={`text-sm font-semibold ${src.available ? 'text-ink-900' : 'text-ink-500'}`}>
                        {src.title}
                      </div>
                      <div className="text-xs text-ink-500 mt-0.5">{src.subtitle}</div>

                      {imported ? (
                        <>
                          <div className="mt-2.5 flex items-center gap-1.5 text-xs text-ink-700">
                            <Check className={`w-3.5 h-3.5 ${needsDesc ? 'text-amber-500' : 'text-emerald-600'}`} />
                            <span className="truncate">{imported.label}</span>
                            <button
                              onClick={() => removeImport(src.id)}
                              className="ml-auto text-ink-400 hover:text-ink-700 shrink-0"
                            >
                              Remove
                            </button>
                          </div>

                          {src.requiresDescription && (
                            <div className="mt-2.5">
                              <label className="block text-[11px] font-medium text-ink-700 mb-1">
                                What is this document? <span className="text-red-500">*</span>
                              </label>
                              <textarea
                                rows={2}
                                autoFocus
                                value={imported.description || ''}
                                onChange={(e) => setDescription(src.id, e.target.value)}
                                placeholder="e.g. Lease agreement with promoter for Bhiwandi factory, FY13–FY17"
                                className={[
                                  'w-full rounded-lg border bg-white p-2 text-xs text-ink-900 resize-y',
                                  'placeholder:text-ink-300 outline-none focus:ring-3',
                                  needsDesc
                                    ? 'border-amber-300 focus:border-amber-400 focus:ring-amber-100'
                                    : 'border-ink-200 focus:border-brand-500 focus:ring-brand-100',
                                ].join(' ')}
                              />
                              {needsDesc && (
                                <p className="mt-1 text-[11px] text-amber-700">
                                  Required — the reviewer needs to know what this file is.
                                </p>
                              )}
                            </div>
                          )}

                          {src.anyType && (
                            <>
                              <input
                                type="file" multiple hidden
                                ref={(el) => { fileRefs.current[src.id] = el }}
                                onChange={(e) => onFiles(src, e.target.files)}
                              />
                              <button
                                onClick={() => fileRefs.current[src.id]?.click()}
                                className="mt-2 text-[11px] font-medium text-brand-600 hover:text-brand-700"
                              >
                                Replace files
                              </button>
                            </>
                          )}
                        </>
                      ) : src.available ? (
                        <div className="mt-2.5">
                          {src.kind === 'upload' ? (
                            <>
                              <input
                                type="file" multiple hidden
                                accept={src.accept}
                                ref={(el) => { fileRefs.current[src.id] = el }}
                                onChange={(e) => onFiles(src, e.target.files)}
                              />
                              <button
                                onClick={() => fileRefs.current[src.id]?.click()}
                                className="text-xs font-medium text-brand-600 hover:text-brand-700"
                              >
                                Choose files
                              </button>
                            </>
                          ) : (
                            <button
                              onClick={() => fetchSource(src)}
                              disabled={!name.trim()}
                              className="text-xs font-medium text-brand-600 hover:text-brand-700
                                         disabled:text-ink-300 disabled:cursor-not-allowed
                                         inline-flex items-center gap-1.5"
                            >
                              {loading && <Spinner className="w-3 h-3" />}
                              {!name.trim() ? 'Enter a company name first' : 'Connect'}
                            </button>
                          )}
                        </div>
                      ) : (
                        <button className="mt-2.5 text-xs font-medium text-ink-400 hover:text-ink-600">
                          Request from client
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </section>

        {/* ---- coverage ---- */}
        <section className="mt-10 rounded-xl border border-ink-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-ink-900">Report coverage</h2>
            <span className="text-sm font-semibold tabular-nums text-ink-900">{pct}%</span>
          </div>
          <div className="mt-2.5 h-1.5 rounded-full bg-ink-100 overflow-hidden">
            <div
              className="h-full bg-brand-500 rounded-full transition-[width] duration-500"
              style={{ width: `${pct}%` }}
            />
          </div>
          <p className="mt-2 text-xs text-ink-400">
            Share of report sections that can be filled automatically from what you have imported.
          </p>
          <ul className="mt-4 space-y-2">
            {SOURCES.map((s) => {
              const on = !!imports[s.id]
              return (
                <li key={s.id} className="flex items-center gap-2.5 text-[13px]">
                  <span className={[
                    'w-4 h-4 rounded-full flex items-center justify-center shrink-0',
                    on ? 'bg-emerald-500 text-white' : 'border border-ink-200',
                  ].join(' ')}>
                    {on && <Check className="w-2.5 h-2.5" />}
                  </span>
                  <span className={`w-44 shrink-0 ${on ? 'text-ink-900 font-medium' : 'text-ink-400'}`}>
                    {s.short}
                  </span>
                  <span className={on ? 'text-ink-600' : 'text-ink-300'}>{s.unlocks}</span>
                </li>
              )
            })}
          </ul>
        </section>

        <div className="mt-8 flex items-center justify-end gap-4 pb-16">
          <button
            onClick={() => onCreate(SAMPLE_ENGAGEMENT)}
            className="h-10 px-4 rounded-lg text-sm font-medium text-ink-500
                       hover:text-ink-900 hover:bg-ink-100 transition"
          >
            Skip — open with sample data
          </button>
          {error && <span className="text-[13px] text-red-600">{error}</span>}
          {missingDescription && (
            <span className="text-[13px] text-amber-700">
              Describe the other documents you uploaded to continue.
            </span>
          )}
          <button
            disabled={!canCreate || !!submitting}
            onClick={submit}
            className="h-10 px-5 rounded-lg bg-brand-600 text-white text-sm font-medium
                       hover:bg-brand-700 transition
                       disabled:bg-ink-200 disabled:text-ink-400 disabled:cursor-not-allowed"
          >
            {submitting ? <span className="inline-flex items-center gap-2">
              <Spinner className="w-3.5 h-3.5" />{submitting}…
            </span> : 'Create engagement →'}
          </button>
        </div>
      </main>
    </div>
  )
}
