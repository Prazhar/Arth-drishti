import { Container, getContainer } from '@cloudflare/containers'

/**
 * The FastAPI app, running in a container because PDF extraction needs
 * poppler's `pdftotext` binary.
 *
 * Requests are routed to a single named instance so that an engagement's
 * in-flight extraction, its SQLite file and its temp files all stay on the
 * same machine. Scaling past one instance means moving the database to
 * Postgres first — see DEPLOY.md.
 */
export class ApiContainer extends Container {
  defaultPort = 8000
  // Extraction of a 400-page report takes ~25s; keep the instance warm well
  // past that so a follow-up request does not pay a cold start.
  sleepAfter = '15m'

  envVars = {
    STORAGE_BACKEND: 'r2',
  }

  onError(error) {
    console.error('container error', error)
    return new Response('upstream container error', { status: 502 })
  }
}

export default {
  async fetch(request, env) {
    return getContainer(env.API_CONTAINER, 'primary').fetch(request)
  },
}
