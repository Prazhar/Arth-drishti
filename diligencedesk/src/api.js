const BASE = import.meta.env.VITE_API ?? 'http://localhost:8000'

async function json(res) {
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.status === 204 ? null : res.json()
}

export const api = {
  createEngagement: (name, industry) =>
    fetch(`${BASE}/engagements`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, industry: industry || null }),
    }).then(json),

  // Cloud Run rejects an HTTP/1 body over 32 MiB, and annual reports often
  // exceed it, so anything large goes straight to storage instead.
  DIRECT_UPLOAD_OVER: 20 * 1024 * 1024,

  startUpload: (eid, body) =>
    fetch(`${BASE}/engagements/${eid}/uploads/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }).then(json),

  completeUpload: (docId) =>
    fetch(`${BASE}/documents/${docId}/complete`, { method: 'POST' }).then(json),

  async uploadDirect(eid, sourceId, file, description, onProgress) {
    const { document_id, upload_uri } = await api.startUpload(eid, {
      filename: file.name,
      source_id: sourceId,
      description: description ?? null,
      content_type: file.type || 'application/pdf',
    })
    const put = await fetch(upload_uri, {
      method: 'PUT',
      headers: { 'Content-Type': file.type || 'application/pdf' },
      body: file,
    })
    if (!put.ok) throw new Error(`storage upload failed (${put.status})`)
    onProgress?.(file.name)
    return api.completeUpload(document_id)
  },

  uploadDocuments: (eid, sourceId, files, description) => {
    const fd = new FormData()
    fd.append('source_id', sourceId)
    if (description) fd.append('description', description)
    for (const f of files) fd.append('files', f)
    return fetch(`${BASE}/engagements/${eid}/documents`, { method: 'POST', body: fd }).then(json)
  },

  connectSource: (eid, sourceId) =>
    fetch(`${BASE}/engagements/${eid}/connect/${sourceId}`, { method: 'POST' }).then(json),

  startExtraction: (eid) =>
    fetch(`${BASE}/engagements/${eid}/extract`, { method: 'POST' }).then(json),

  getEngagement: (eid) => fetch(`${BASE}/engagements/${eid}`).then(json),
  getSections: (eid) => fetch(`${BASE}/engagements/${eid}/sections`).then(json),
  getFacts: (eid) => fetch(`${BASE}/engagements/${eid}/facts`).then(json),
  getExceptions: (eid) => fetch(`${BASE}/engagements/${eid}/exceptions`).then(json),
  getDashboard: (eid) => fetch(`${BASE}/engagements/${eid}/dashboard`).then(json),
  getProfile: (eid) => fetch(`${BASE}/engagements/${eid}/profile`).then(json),
  getMetrics: (eid) => fetch(`${BASE}/engagements/${eid}/metrics`).then(json),
  getCommentary: (eid) => fetch(`${BASE}/engagements/${eid}/commentary`).then(json),
  patchException: (id, patch) =>
    fetch(`${BASE}/exceptions/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }).then(json),

  patchSection: (eid, sid, patch) =>
    fetch(`${BASE}/engagements/${eid}/sections/${sid}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }).then(json),
}
