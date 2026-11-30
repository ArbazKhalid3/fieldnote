export const categories = ['Uncategorized', 'HVAC', 'Electrical', 'Plumbing', 'Facilities', 'Hardware', 'Software', 'Network'] as const
export const statuses = ['Open', 'In progress', 'Resolved'] as const

export type Ticket = {
  location: string
  equipment: string
  issue: string
  category: (typeof categories)[number]
  status: (typeof statuses)[number]
}

export type Region = { start: number; end: number }

export type Report = {
  id: string
  created_at: string
  ticket: Ticket | null
  preview_wav?: string | null
  result: {
    metadata: { filename: string; format: string; sample_rate: number; channels: number; analysis_sample_rate: number; duration_seconds: number }
    transcript: string
    reviewed_transcript?: string
    transcript_segments: (Region & { text: string })[]
    speech_regions: Region[]
    metrics: { model: string; vad: string; language: string; enhancement: string; processing_seconds: number; real_time_factor: number }
    draft: Ticket
    notice?: string
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new Error('Could not reach FieldNote. Check that the Python server is running.')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok || body === null) {
    throw new Error(typeof body?.detail === 'string' ? body.detail :
      Array.isArray(body?.detail) ? 'Check the required fields and try again.' :
      'The server could not complete the request. Check the Python terminal.')
  }
  return body as T
}

export function analyze(file: File, enhance: boolean) {
  const form = new FormData()
  form.append('file', file)
  form.append('enhance', String(enhance))
  return request<Report>('/analyses', { method: 'POST', body: form })
}

export const history = () => request<Report[]>('/analyses')
export const getReport = (id: string) => request<Report>(`/analyses/${id}`)
export const updateTranscript = (id: string, text: string) => request<Report>(`/analyses/${id}/transcript`, {
  method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
})
export const saveTicket = (id: string, ticket: Ticket) => request<Report>(`/analyses/${id}/ticket`, {
  method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(ticket),
})
