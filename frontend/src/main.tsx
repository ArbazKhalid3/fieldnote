import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { analyze, categories, getReport, history, saveTicket, statuses, updateTranscript } from './api'
import type { Report, Ticket } from './api'
import './style.css'

type Job = { file: File; state: 'Waiting' | 'Processing' | 'Complete' | 'Failed'; report?: Report; error?: string }
type Selection = { report: Report; file?: File }
type View = 'create' | 'history'

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}

function Recorder({ onFile, onCaptureChange, disabled }: {
  onFile: (file: File) => void; onCaptureChange: (capturing: boolean) => void; disabled: boolean
}) {
  const [state, setState] = useState<'idle' | 'starting' | 'recording'>('idle')
  const [error, setError] = useState('')
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const mounted = useRef(true)

  useEffect(() => () => {
    mounted.current = false
    window.clearTimeout(timer.current)
    if (recorder.current && recorder.current.state !== 'inactive') recorder.current.stop()
    recorder.current?.stream.getTracks().forEach((track) => track.stop())
  }, [])

  async function start() {
    setError('')
    setState('starting')
    onCaptureChange(true)
    let stream: MediaStream | undefined
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
        throw new Error('Microphone recording is unavailable. Upload an audio file instead.')
      }
      const supported = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find((type) => MediaRecorder.isTypeSupported(type))
      if (!supported) throw new Error('This browser cannot record a supported format. Upload an audio file instead.')
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!mounted.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      const activeStream = stream
      const active = new MediaRecorder(activeStream, { mimeType: supported })
      recorder.current = active
      const chunks: Blob[] = []
      active.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data) }
      active.onstop = () => {
        window.clearTimeout(timer.current)
        activeStream.getTracks().forEach((track) => track.stop())
        recorder.current = null
        if (!mounted.current) return
        setState('idle')
        onCaptureChange(false)
        if (!chunks.length) {
          setError('No audio was captured. Try recording again.')
          return
        }
        const ext = supported.includes('webm') ? 'webm' : supported.includes('ogg') ? 'ogg' : 'm4a'
        onFile(new File(chunks, `voice-note.${ext}`, { type: active.mimeType }))
      }
      active.start()
      setState('recording')
      timer.current = window.setTimeout(() => { if (active.state === 'recording') active.stop() }, 29_000)
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop())
      if (!mounted.current) return
      setState('idle')
      onCaptureChange(false)
      setError(error instanceof DOMException ? 'Microphone access failed. Check your browser permissions or upload a file.' : message(error))
    }
  }

  return <>
    <button type="button" className={state === 'recording' ? 'recording' : 'secondary'} disabled={state === 'starting' || disabled}
      onClick={() => state === 'recording' ? recorder.current?.stop() : void start()}>
      {state === 'recording' ? '■ Stop recording' : state === 'starting' ? 'Connecting…' : '● Record audio'}
    </button>
    {error && <p className="error" role="alert">{error}</p>}
  </>
}

function OriginalAudio({ file, segments }: {
  file: File
  segments: Report['result']['transcript_segments']
}) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const [url, setUrl] = useState('')
  const [playbackError, setPlaybackError] = useState('')

  useEffect(() => {
    const next = URL.createObjectURL(file)
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [file])

  async function playFrom(start: number) {
    const audio = audioRef.current
    if (!audio) return

    setPlaybackError('')
    try {
      audio.currentTime = start
      await audio.play()
    } catch {
      setPlaybackError('Audio could not play. Try the player controls.')
    }
  }

  return (
    <section className="audio-label">
      <h3>Original recording</h3>
      <audio ref={audioRef} aria-label="Original recording"
        controls preload="metadata" src={url || undefined} />

      {segments.length > 0 && (
        <>
          <h3>Timestamped transcript</h3>
          <ul>
            {segments.map(({ start, end, text }, index) => (
              <li key={index}>
                <button type="button" className="text-button" disabled={!url}
                  aria-label={`Play from ${start.toFixed(1)} seconds`}
                  onClick={() => void playFrom(start)}>
                  {start.toFixed(1)}–{end.toFixed(1)} s
                </button>{' '}
                {text}
              </li>
            ))}
          </ul>
        </>
      )}

      {playbackError && <p className="error" role="alert">{playbackError}</p>}
    </section>
  )
}

function Editor({ selection, onReportUpdate }: { selection: Selection; onReportUpdate: (report: Report) => void }) {
  const { report, file } = selection
  const { result } = report
  const [ticket, setTicket] = useState<Ticket>(report.ticket ?? result.draft)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const currentTranscript = result.reviewed_transcript ?? result.transcript
  const siteMention = currentTranscript.match(/\b(?:block|building|wing)\b/i)?.[0]
  const locationNeedsReview = siteMention && !new RegExp(`\\b${siteMention}\\s+[^,\\s]+`, 'i').test(ticket.location)
  const [reviewText, setReviewText] = useState(currentTranscript)
  const [reviewing, setReviewing] = useState(false)
  const [reviewFeedback, setReviewFeedback] = useState('')
  const [reviewError, setReviewError] = useState('')

  function field<K extends keyof Ticket>(key: K, value: Ticket[K]) {
    setTicket((previous) => ({ ...previous, [key]: value }))
    setFeedback('')
    setError('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      const updated = await saveTicket(report.id, ticket)
      onReportUpdate(updated)
      setTicket(updated.ticket ?? ticket)
      setFeedback('Ticket saved.')
    } catch (error) {
      setError(message(error))
    } finally {
      setSaving(false)
    }
  }

  async function submitTranscript(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setReviewing(true)
    setReviewFeedback('')
    setReviewError('')
    setFeedback('')
    try {
      const updated = await updateTranscript(report.id, reviewText.trim())
      const nextDraft = updated.result.draft
      setTicket((previous) => {
        const next = { ...previous }
        for (const key of ['location', 'equipment', 'issue', 'category'] as const) {
          if (!previous[key] || previous[key] === result.draft[key]) {
            Object.assign(next, { [key]: nextDraft[key] })
          }
        }
        return next
      })
      setReviewText(updated.result.reviewed_transcript ?? updated.result.transcript)
      onReportUpdate(updated)
      setReviewFeedback('Transcript saved. Review the updated draft before saving the ticket.')
    } catch (error) {
      setReviewError(message(error))
    } finally {
      setReviewing(false)
    }
  }

  function exportJson() {
    const { preview_wav: _preview, ...data } = report
    const file = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(file)
    const link = document.createElement('a')
    link.href = url
    link.download = `fieldnote-${report.id.slice(0, 8)}.json`
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const duration = result.metadata.duration_seconds
  const regionLabels = result.speech_regions.map(({ start, end }) => `${start.toFixed(2)} to ${end.toFixed(2)} seconds`).join(', ')
  return <div className="result-grid">
    <section className="card">
      <div className="card-heading"><h2>{report.ticket ? 'Maintenance ticket' : 'Review draft'}</h2><span className="ref">{report.id.slice(0, 8).toUpperCase()}</span></div>
      <p className="muted">Check the fields against the recording before saving.</p>
      <form className="editor" onSubmit={submit}>
        <div className="form-row">
          <label>Location<input required maxLength={100} placeholder="Block F, Room 115" value={ticket.location}
            aria-describedby={locationNeedsReview ? 'location-review' : undefined}
            onChange={(e) => field('location', e.target.value)} /></label>
          <label>Equipment or fixture (optional)<input maxLength={100} placeholder="2 AC units" value={ticket.equipment} onChange={(e) => field('equipment', e.target.value)} /></label>
        </div>
        {locationNeedsReview && <p id="location-review" className="small location-review" role="status">
          A {siteMention.toLowerCase()} was mentioned, but its code is missing from the location. Check the block and room against the recording.
        </p>}
        <label>Issue<textarea required maxLength={1000} rows={3} value={ticket.issue} onChange={(e) => field('issue', e.target.value)} /></label>
        <div className="form-row">
          <label>Category<select value={ticket.category} onChange={(e) => field('category', e.target.value as Ticket['category'])}>{categories.map((value) => <option key={value}>{value}</option>)}</select></label>
          <label>Status<select value={ticket.status} onChange={(e) => field('status', e.target.value as Ticket['status'])}>{statuses.map((value) => <option key={value}>{value}</option>)}</select></label>
        </div>
        <div className="actions"><button disabled={saving || reviewing}>{saving ? 'Saving…' : 'Save ticket'}</button><button type="button" className="secondary" onClick={exportJson}>Export JSON</button></div>
        {feedback && <p className="success" role="status">{feedback}</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </section>
    <section className="card analysis">
      <div className="card-heading"><h2>Speech analysis</h2><span className="tag">{result.metadata.format.toUpperCase()}</span></div>
      <div className="metrics">
        <div><strong>{duration.toFixed(1)} s</strong><span>Audio duration</span></div>
        <div><strong>{result.metrics.processing_seconds.toFixed(2)} s</strong><span>Processing time</span></div>
        <div><strong>{result.metrics.real_time_factor.toFixed(2)}×</strong><span>Real-time factor</span></div>
      </div>
      {(!file || result.transcript_segments.length === 0) && (
        <div className="transcript">
          <h3>Transcript</h3>
          <p>{result.transcript || result.notice || 'No words were transcribed.'}</p>
        </div>
      )}
      <h3>Speech timeline</h3>
      <div className="timeline" role="img" aria-label={`Detected speech: ${regionLabels}`}>
        {result.speech_regions.map(({ start, end }) => <span key={start} title={`${start.toFixed(2)}–${end.toFixed(2)} s`}
          style={{ left: `${100 * start / duration}%`, width: `${100 * (end - start) / duration}%` }} />)}
      </div>
      <div className="timeline-label"><span>0 s</span><span>{result.speech_regions.length} speech {result.speech_regions.length === 1 ? 'region' : 'regions'}</span><span>{duration.toFixed(1)} s</span></div>
      <p className="muted small">{result.metadata.sample_rate.toLocaleString()} Hz · {result.metadata.channels === 1 ? 'Mono' : 'Stereo'} · {result.metrics.model} · Denoising {result.metrics.enhancement.toLowerCase()}</p>
      {file && <OriginalAudio file={file} segments={result.transcript_segments} />}
      {report.preview_wav && <label className="audio-label">Noise-reduced recording<audio aria-label="Noise-reduced recording" controls src={`data:audio/wav;base64,${report.preview_wav}`} /></label>}
      <details className="transcript-review">
        <summary>{result.reviewed_transcript ? 'Review transcript correction' : 'Correct transcript'}</summary>
        <form className="editor" onSubmit={submitTranscript}>
          <label>Reviewed transcript
            <textarea required maxLength={4000} rows={3} value={reviewText} disabled={reviewing}
              onChange={(event) => {
                setReviewText(event.target.value)
                setReviewFeedback('')
                setReviewError('')
              }} />
          </label>
          <p className="muted small">Update the suggested fields from your correction. The original transcript and your ticket edits are kept.</p>
          <div><button type="submit" className="secondary"
            disabled={saving || reviewing || !reviewText.trim() || reviewText.trim() === currentTranscript}>
            {reviewing ? 'Updating…' : 'Update draft'}
          </button></div>
          {reviewFeedback && <p className="success" role="status">{reviewFeedback}</p>}
          {reviewError && <p className="error" role="alert">{reviewError}</p>}
        </form>
      </details>
    </section>
  </div>
}

function App() {
  const [view, setView] = useState<View>('create')
  const [files, setFiles] = useState<File[]>([])
  const [enhance, setEnhance] = useState(false)
  const [jobs, setJobs] = useState<Job[]>([])
  const [busy, setBusy] = useState(false)
  const [capturing, setCapturing] = useState(false)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [reports, setReports] = useState<Report[]>([])
  const [historyQuery, setHistoryQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [historyError, setHistoryError] = useState('')

  function replaceFiles(next: File[]) {
    setFiles(next)
    setJobs([])
    setSelection(null)
  }

  async function run() {
    setBusy(true)
    setSelection(null)
    const next: Job[] = files.map((file) => ({ file, state: 'Waiting' }))
    setJobs(next.slice())
    let selected = false
    for (const [index, file] of files.entries()) {
      next[index] = { file, state: 'Processing' }
      setJobs(next.slice())
      try {
        const report = await analyze(file, enhance)
        next[index] = { file, state: 'Complete', report }
        if (!selected) {
          setSelection({ report, file })
          selected = true
        }
      } catch (error) {
        next[index] = { file, state: 'Failed', error: message(error) }
      }
      setJobs(next.slice())
    }
    setBusy(false)
  }

  async function openHistory() {
    setView('history')
    setSelection(null)
    setHistoryError('')
    setLoadingHistory(true)
    try { setReports(await history()) }
    catch (error) { setHistoryError(message(error)) }
    finally { setLoadingHistory(false) }
  }

  async function openReport(id: string) {
    setHistoryError('')
    try { setSelection({ report: await getReport(id) }) }
    catch (error) { setHistoryError(message(error)) }
  }

  function onReportUpdate(report: Report) {
    setReports((previous) => previous.map((item) => item.id === report.id ? report : item))
    setJobs((previous) => previous.map((job) => job.report?.id === report.id ?
      { ...job, report: { ...report, preview_wav: job.report.preview_wav } } : job))
    setSelection((previous) => previous?.report.id === report.id ?
      { ...previous, report: { ...report, preview_wav: previous.report.preview_wav } } : previous)
  }

  const searchTerms = historyQuery.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const hasFilters = searchTerms.length > 0 || Boolean(statusFilter || categoryFilter)
  const displayed = reports.filter((report) => {
    const fields = report.ticket ?? report.result.draft
    const status = report.ticket?.status ?? 'Draft'
    if (statusFilter && status !== statusFilter) return false
    if (categoryFilter && fields.category !== categoryFilter) return false

    const searchable = [fields.location, fields.equipment, fields.issue, report.result.metadata.filename, report.id]
      .join(' ').toLowerCase()
    return searchTerms.every((term) => searchable.includes(term))
  })
  return <>
    <header className="topbar"><div className="top-inner">
      <div className="brand"><span className="mark" aria-hidden="true"><i /><i /><i /><i /><i /></span><strong>FieldNote</strong></div>
      <nav aria-label="Main navigation">
        <button className={view === 'create' ? 'nav active' : 'nav'} aria-current={view === 'create' ? 'page' : undefined}
          onClick={() => { if (view !== 'create') { setSelection(null); setView('create') } }} disabled={loadingHistory}>New report</button>
        <button className={view === 'history' ? 'nav active' : 'nav'} aria-current={view === 'history' ? 'page' : undefined}
          onClick={() => void openHistory()} disabled={busy || capturing || loadingHistory}>Report history</button>
      </nav>
    </div></header>
    <main>
      {view === 'create' ? <>
        <div className="intro"><h1>New maintenance report</h1><p>Turn a spoken campus maintenance issue into a ticket you can review and track.</p></div>
        <section className="card capture">
          <div><h2>Add a voice note</h2><p className="muted">Say where the problem is, what is affected, and what went wrong.</p>
            <p className="muted small">For location codes, try “Block Foxtrot, room one one five.”</p></div>
          <div className="upload-box">
            <div className="actions">
              <label className={`file-button ${busy || capturing ? 'disabled' : ''}`}>
                Choose audio<input type="file" accept=".wav,.mp3,.webm,.weba,.ogg,.m4a,.mp4" multiple disabled={busy || capturing}
                  onChange={(event) => { replaceFiles(Array.from(event.target.files ?? [])); event.target.value = '' }} />
              </label>
              <Recorder onFile={(file) => replaceFiles([file])} onCaptureChange={setCapturing} disabled={busy} />
            </div>
            <span className="small muted">Up to 30 seconds and 12 MiB per file · WAV, MP3, WebM/WebA, Ogg, M4A or MP4 audio</span>
            {files.length > 0 && <p className="file-names">{files.map((file) => file.name).join(', ')}</p>}
          </div>
          <div className="capture-footer">
            <label className="check"><input type="checkbox" checked={enhance} disabled={busy} onChange={(event) => setEnhance(event.target.checked)} /> Reduce background noise</label>
            <button type="button" disabled={files.length === 0 || busy || capturing} onClick={() => void run()}>{busy ? 'Analyzing…' : files.length > 1 ? `Analyze ${files.length} files` : 'Analyze recording'}</button>
          </div>
        </section>
        {jobs.length > 0 && <section className="card jobs" aria-live="polite">
          <div className="card-heading"><h2>Processing results</h2><span className="small muted">{jobs.filter((job) => job.state === 'Complete').length} complete · {jobs.filter((job) => job.state === 'Failed').length} failed</span></div>
          <ul>{jobs.map((job, index) => <li key={index}>
            <span className="job-file">{job.file.name}{job.error && <small className="error">{job.error}</small>}</span>
            {job.report ? <button type="button" className="text-button" onClick={() => job.report && setSelection({ report: job.report, file: job.file })}>Review</button> : <span className={job.error ? 'error' : 'muted'}>{job.state}</span>}
          </li>)}</ul>
        </section>}
      </> : <>
        <div className="intro"><h1>Report history</h1><p>Reopen an analysis or update a saved maintenance ticket.</p></div>
        <section className="card jobs">
          <h2>Reports</h2>
          <div className="history-filters" role="search" aria-label="Find maintenance reports">
            <label className="history-search">Search reports
              <input type="search" placeholder="Location, equipment, or issue" value={historyQuery}
                onChange={(event) => setHistoryQuery(event.target.value)} />
            </label>
            <label>Status
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                <option value="">All statuses</option>
                <option value="Draft">Drafts</option>
                {statuses.map((value) => <option key={value}>{value}</option>)}
              </select>
            </label>
            <label>Category
              <select value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)}>
                <option value="">All categories</option>
                {categories.map((value) => <option key={value}>{value}</option>)}
              </select>
            </label>
            <button type="button" className="secondary" disabled={!hasFilters} onClick={() => {
              setHistoryQuery('')
              setStatusFilter('')
              setCategoryFilter('')
            }}>Clear filters</button>
          </div>
          {loadingHistory && <p className="muted" role="status">Loading reports…</p>}
          {historyError && <p className="error" role="alert">{historyError}</p>}
          {!loadingHistory && !historyError && <p className="small muted" role="status">
            {displayed.length > 0 ? `Showing ${displayed.length} of ${reports.length} reports` :
              reports.length === 0 ? 'No reports yet.' : 'No reports match these filters.'}
          </p>}
          <ul>{displayed.map((report) => {
            const fields = report.ticket ?? report.result.draft
            const title = [fields.location, fields.equipment].filter(Boolean).join(' · ') || report.result.metadata.filename
            return <li key={report.id}>
              <span className="job-file">{title}
                <small className="muted">{report.ticket?.status ?? 'Draft'} · {fields.category} · {new Date(report.created_at).toLocaleString()}</small>
              </span>
              <button type="button" className="text-button" onClick={() => void openReport(report.id)}>Open</button>
            </li>
          })}</ul>
        </section>
      </>}
      {selection && <Editor key={selection.report.id} selection={selection} onReportUpdate={onReportUpdate} />}
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
