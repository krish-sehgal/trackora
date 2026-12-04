import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import './App.css'
import { fetchReports, mediaUrl } from './api'
import type { ApiDetection, ApiReport } from './api'

type Severity = ApiReport['severity']
type SeverityFilter = 'All' | Severity

type ReportView = {
  evidenceTimestamp: number | null
  detector: string | null
  id: number
  code: string
  createdAt: string
  latitude: number | null
  longitude: number | null
  durationSeconds: number
  framesAnalyzed: number
  potholesDetected: number
  confidence: number
  severity: Severity
  thumbnailUrl: string | null
  detections: ApiDetection[]
}

type IconName =
  | 'alert'
  | 'arrow-left'
  | 'chevron-right'
  | 'clock'
  | 'external'
  | 'file'
  | 'gauge'
  | 'image'
  | 'inbox'
  | 'refresh'
  | 'search'
  | 'target'

const POLL_INTERVAL_MS = 10000
const SEVERITIES: Severity[] = ['High', 'Medium', 'Low']

const ICON_PATHS: Record<IconName, ReactNode> = {
  alert: (
    <>
      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
      <path d="M12 9v4M12 17h.01" />
    </>
  ),
  'arrow-left': <path d="M19 12H5M12 19l-7-7 7-7" />,
  'chevron-right': <path d="m9 18 6-6-6-6" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  external: (
    <>
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
      <path d="M15 3h6v6M10 14 21 3" />
    </>
  ),
  file: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
      <path d="M14 2v6h6M8 13h8M8 17h6" />
    </>
  ),
  gauge: (
    <>
      <path d="M4 18a8 8 0 1 1 16 0" />
      <path d="m12 14 4-4" />
      <circle cx="12" cy="14" r="1" />
    </>
  ),
  image: (
    <>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <circle cx="9" cy="9" r="1.5" />
      <path d="m21 15-5-5L5 21" />
    </>
  ),
  inbox: (
    <>
      <path d="M22 12h-6l-2 3h-4l-2-3H2" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11Z" />
    </>
  ),
  refresh: (
    <>
      <path d="M21 12a9 9 0 0 1-15.5 6.2L3 16" />
      <path d="M3 12a9 9 0 0 1 15.5-6.2L21 8" />
      <path d="M3 21v-5h5M21 3v5h-5" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-4-4" />
    </>
  ),
  target: (
    <>
      <circle cx="12" cy="12" r="8" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
}

function Icon({ name, size = 18, className }: { name: IconName; size?: number; className?: string }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {ICON_PATHS[name]}
    </svg>
  )
}

function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M7.5 21 10 3h4l2.5 18" />
        <path d="M12 6.5v2.5M12 12v2.5M12 17.5V20" />
      </svg>
    </span>
  )
}

function relativeTime(iso: string) {
  const timestamp = new Date(iso).getTime()
  if (Number.isNaN(timestamp)) return 'Unknown time'
  const seconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000))
  if (seconds < 60) return 'Just now'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} hr ago`
  const days = Math.floor(hours / 24)
  return `${days} d ago`
}

function formatDateTime(iso: string) {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return 'Unknown'
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function formatClock(date: Date) {
  return date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
}

function hasCoordinates(report: ReportView): report is ReportView & { latitude: number; longitude: number } {
  return report.latitude !== null && report.longitude !== null
}

function formatCoordinates(latitude: number, longitude: number) {
  const lat = `${Math.abs(latitude).toFixed(4)} ${latitude >= 0 ? 'N' : 'S'}`
  const lon = `${Math.abs(longitude).toFixed(4)} ${longitude >= 0 ? 'E' : 'W'}`
  return `${lat}, ${lon}`
}

function formatConfidence(value: number) {
  return `${Math.round(value * 100)}%`
}

function formatDuration(seconds: number) {
  return `${seconds.toFixed(1)} seconds`
}

function reportLocation(report: ReportView) {
  return hasCoordinates(report) ? formatCoordinates(report.latitude, report.longitude) : 'Location not captured'
}

function toReportView(report: ApiReport): ReportView {
  return {
    evidenceTimestamp: report.evidence_timestamp ?? null,
    detector: report.detector ?? null,
    id: report.id,
    code: `TRK-${String(report.id).padStart(4, '0')}`,
    createdAt: report.created_at,
    latitude: report.latitude,
    longitude: report.longitude,
    durationSeconds: report.duration_seconds,
    framesAnalyzed: report.frames_analyzed,
    potholesDetected: report.potholes_detected,
    confidence: report.max_confidence,
    severity: report.severity,
    thumbnailUrl: mediaUrl(report.thumbnail_url),
    detections: report.detections ?? [],
  }
}

function Badge({ severity }: { severity: Severity }) {
  return <span className={`badge badge--${severity.toLowerCase()}`}>{severity}</span>
}

function StatCard({
  icon,
  label,
  value,
  hint,
  tone,
}: {
  icon: IconName
  label: string
  value: string
  hint: string
  tone: 'indigo' | 'red' | 'amber' | 'green'
}) {
  return (
    <article className="stat-card">
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        <span className={`stat-icon stat-icon--${tone}`}>
          <Icon name={icon} size={18} />
        </span>
      </div>
      <strong className="stat-value">{value}</strong>
      <span className="stat-hint">{hint}</span>
    </article>
  )
}

function ReportRow({ report, onOpen }: { report: ReportView; onOpen: (report: ReportView) => void }) {
  const location = reportLocation(report)

  return (
    <tr className="report-row" onClick={() => onOpen(report)}>
      <td>
        <div className="report-cell">
          <span className="report-thumb">
            {report.thumbnailUrl ? (
              <img src={report.thumbnailUrl} alt="" loading="lazy" />
            ) : (
              <span className="thumb-empty">
                <Icon name="image" size={16} />
              </span>
            )}
          </span>
          <span className="report-identity">
            <button
              type="button"
              className="report-link"
              onClick={(event) => {
                event.stopPropagation()
                onOpen(report)
              }}
              aria-label={`Open ${report.code}, ${report.severity} severity, ${report.potholesDetected} potholes detected`}
            >
              {report.code}
            </button>
            <span className="report-location" title={location}>
              {location}
            </span>
          </span>
        </div>
      </td>
      <td>
        <Badge severity={report.severity} />
      </td>
      <td className="col-time report-time" title={formatDateTime(report.createdAt)}>
        {relativeTime(report.createdAt)}
      </td>
      <td className="col-count report-number">{report.potholesDetected}</td>
      <td className="col-confidence report-confidence">{formatConfidence(report.confidence)}</td>
      <td className="report-open-cell">
        <span className="row-arrow" aria-hidden="true">
          <Icon name="chevron-right" size={16} />
        </span>
      </td>
    </tr>
  )
}

function EmptyState({
  title,
  message,
  actionLabel,
  onAction,
}: {
  title: string
  message: string
  actionLabel?: string
  onAction?: () => void
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <Icon name="inbox" size={24} />
      </span>
      <h3>{title}</h3>
      <p>{message}</p>
      {actionLabel && onAction && (
        <button type="button" className="secondary-btn" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  )
}

function LoadingState() {
  return (
    <>
      <p className="sr-only" role="status">
        Loading reports
      </p>
      <div className="stats-grid" aria-hidden="true">
        {Array.from({ length: 4 }, (_, index) => (
          <div key={index} className="skeleton skeleton-stat" />
        ))}
      </div>
      <div className="panel reports-panel" aria-hidden="true">
        <div className="skeleton skeleton-heading" />
        <div className="table-skeleton">
          {Array.from({ length: 6 }, (_, index) => (
            <div key={index} className="skeleton skeleton-row" />
          ))}
        </div>
      </div>
    </>
  )
}

function Dashboard({
  reports,
  loading,
  error,
  query,
  severity,
  onQueryChange,
  onSeverityChange,
  onClearFilters,
  onOpen,
  onRefresh,
  refreshing,
}: {
  reports: ReportView[]
  loading: boolean
  error: string | null
  query: string
  severity: SeverityFilter
  onQueryChange: (value: string) => void
  onSeverityChange: (value: SeverityFilter) => void
  onClearFilters: () => void
  onOpen: (report: ReportView) => void
  onRefresh: () => void
  refreshing: boolean
}) {
  const stats = useMemo(() => {
    const total = reports.length
    const high = reports.filter((report) => report.severity === 'High').length
    const potholes = reports.reduce((sum, report) => sum + report.potholesDetected, 0)
    const averageConfidence = total
      ? reports.reduce((sum, report) => sum + report.confidence, 0) / total
      : 0
    return { total, high, potholes, averageConfidence }
  }, [reports])

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase()
    return reports.filter((report) => {
      if (severity !== 'All' && report.severity !== severity) return false
      if (!term) return true
      return `${report.code} ${report.id} ${reportLocation(report)}`.toLowerCase().includes(term)
    })
  }, [reports, query, severity])

  const filtersActive = query.trim().length > 0 || severity !== 'All'
  const resultLabel = filtersActive
    ? `${filtered.length} of ${reports.length} reports`
    : `${reports.length} report${reports.length === 1 ? '' : 's'}`

  return (
    <main className="page" aria-busy={loading}>
      <section className="page-intro">
        <div>
          <p className="eyebrow">Dashboard</p>
          <h1>Road reports</h1>
          <p>Pothole detections captured by the Trackora mobile app. The list refreshes automatically every 10 seconds.</p>
        </div>
      </section>

      {loading ? (
        <LoadingState />
      ) : (
        <>
          {error && (
            <div className="notice notice--error" role="alert">
              <span className="notice-icon">
                <Icon name="alert" size={18} />
              </span>
              <div className="notice-copy">
                <strong>Could not refresh reports</strong>
                <span>{error} Showing the last successful results.</span>
              </div>
              <button type="button" className="notice-action" onClick={onRefresh}>
                Try again
              </button>
            </div>
          )}

          <section className="stats-grid" aria-label="Report summary">
            <StatCard
              icon="file"
              label="Stored reports"
              value={String(stats.total)}
              hint="Clips analyzed by the backend"
              tone="indigo"
            />
            <StatCard
              icon="alert"
              label="High severity"
              value={String(stats.high)}
              hint={stats.total ? `${Math.round((stats.high / stats.total) * 100)}% of stored reports` : 'No reports yet'}
              tone="red"
            />
            <StatCard
              icon="target"
              label="Potholes flagged"
              value={String(stats.potholes)}
              hint="Candidates found across all clips"
              tone="amber"
            />
            <StatCard
              icon="gauge"
              label="Mean confidence"
              value={formatConfidence(stats.averageConfidence)}
              hint="Average peak detector confidence"
              tone="green"
            />
          </section>

          <section className="panel reports-panel" aria-labelledby="reports-heading">
            <div className="panel-head">
              <div>
                <h2 id="reports-heading">Recent reports</h2>
                <p>Newest first. Select a report to view its clip details.</p>
              </div>
              <span className="result-count">{resultLabel}</span>
            </div>

            <div className="toolbar">
              <label className="search-field">
                <Icon name="search" size={17} />
                <span className="sr-only">Search reports</span>
                <input
                  type="search"
                  value={query}
                  onChange={(event) => onQueryChange(event.target.value)}
                  placeholder="Search reports by ID or location"
                />
              </label>
              <div className="filter-group" role="group" aria-label="Filter by severity">
                {(['All', ...SEVERITIES] as SeverityFilter[]).map((option) => (
                  <button
                    key={option}
                    type="button"
                    className="filter-btn"
                    aria-pressed={severity === option}
                    onClick={() => onSeverityChange(option)}
                  >
                    {option}
                  </button>
                ))}
              </div>
            </div>

            {reports.length === 0 ? (
              <EmptyState
                title="No reports yet"
                message="Record a 10-second clip in the Trackora mobile app. New detections appear here automatically."
              />
            ) : filtered.length === 0 ? (
              <EmptyState
                title="No matching reports"
                message="Try a different search term or severity filter."
                actionLabel="Clear filters"
                onAction={onClearFilters}
              />
            ) : (
              <div className="reports-table-wrap">
                <table className="reports-table">
                  <caption className="sr-only">Pothole reports</caption>
                  <thead>
                    <tr>
                      <th scope="col">Report</th>
                      <th scope="col">Severity</th>
                      <th scope="col" className="col-time">
                        Captured
                      </th>
                      <th scope="col" className="col-count">
                        Potholes
                      </th>
                      <th scope="col" className="col-confidence">
                        Confidence
                      </th>
                      <th scope="col">
                        <span className="sr-only">Open report</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((report) => (
                      <ReportRow key={report.id} report={report} onOpen={onOpen} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {refreshing && !loading && (
        <p className="sr-only" role="status">
          Refreshing reports
        </p>
      )}
    </main>
  )
}

function EvidenceImage({ report }: { report: ReportView }) {
  const [frameSize, setFrameSize] = useState<{ width: number; height: number } | null>(null)
  const timestamp = report.evidenceTimestamp ?? 0
  const boxes = report.detections.filter((detection) => Math.abs(detection.timestamp_seconds - timestamp) < 0.001)
  const caption =
    boxes.length > 0
      ? `${boxes.length} pothole${boxes.length === 1 ? '' : 's'} marked in this frame`
      : report.detections.length > 0
        ? 'No potholes marked in the evidence frame'
        : 'First frame of the analyzed clip'

  return (
    <figure className="detail-media">
      {report.thumbnailUrl ? (
        <div className="evidence-frame">
          <div className="evidence-canvas">
            <img
              src={report.thumbnailUrl}
              alt={`Evidence frame from report ${report.code}`}
              onLoad={(event) => {
                const image = event.currentTarget
                setFrameSize({ width: image.naturalWidth, height: image.naturalHeight })
              }}
            />
            {frameSize && boxes.length > 0 && (
              <svg
                className="evidence-overlay"
                viewBox={`0 0 ${frameSize.width} ${frameSize.height}`}
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                {boxes.map((detection, index) => (
                  <rect
                    key={`${detection.timestamp_seconds}-${index}`}
                    x={detection.bounding_box.x}
                    y={detection.bounding_box.y}
                    width={detection.bounding_box.width}
                    height={detection.bounding_box.height}
                  />
                ))}
              </svg>
            )}
          </div>
        </div>
      ) : (
        <span className="detail-media-empty">
          <Icon name="image" size={30} />
          <span>No thumbnail was saved for this clip.</span>
        </span>
      )}
      <figcaption>
        <Icon name="image" size={14} />
        {caption}
        {report.evidenceTimestamp !== null && ` at ${timestamp.toFixed(2)}s`}
      </figcaption>
    </figure>
  )
}

function ReportDetail({ report, onBack }: { report: ReportView; onBack: () => void }) {
  const coordinates = hasCoordinates(report)
    ? formatCoordinates(report.latitude, report.longitude)
    : 'Not captured'
  const mapHref = hasCoordinates(report)
    ? `https://www.google.com/maps/search/?api=1&query=${report.latitude},${report.longitude}`
    : null
  const clipLength = `${report.durationSeconds.toFixed(1)}-second clip`
  const summary =
    report.potholesDetected === 0
      ? `No potholes were confirmed in this report from ${report.framesAnalyzed} sampled frames in this ${clipLength}. Peak reported confidence was ${formatConfidence(report.confidence)}.`
      : `${report.potholesDetected} pothole candidate${report.potholesDetected === 1 ? '' : 's'} found across ${report.framesAnalyzed} sampled frames in this ${clipLength}. Peak detector confidence was ${formatConfidence(report.confidence)}.`

  return (
    <main className="page detail-page">
      <button type="button" className="back-btn" onClick={onBack}>
        <Icon name="arrow-left" size={17} />
        Back to reports
      </button>

      <section className="detail-heading">
        <div>
          <p className="eyebrow">{report.code}</p>
          <h1>
            Road report <Badge severity={report.severity} />
          </h1>
          <p>
            Captured {relativeTime(report.createdAt)}, {formatDateTime(report.createdAt)}
          </p>
        </div>
      </section>

      <div className="detail-grid">
        <div className="detail-main">
          <EvidenceImage key={report.id} report={report} />

          <section className="panel detail-summary">
            <h2>Detection summary</h2>
            <p>{summary}</p>
            <p className="detector-note">{report.detector?.startsWith('onnx:')
              ? 'Count estimates unique tracks confirmed across multiple frames. Confidence is a model score, not measured accuracy. Severity is an uncalibrated triage rule.'
              : 'Legacy report: counts may include repeated detections across frames.'}</p>
          </section>
        </div>

        <aside className="detail-side">
          <section className="panel">
            <h2>Report details</h2>
            <dl className="detail-list">
              <div>
                <dt>Report ID</dt>
                <dd>{report.code}</dd>
              </div>
              <div>
                <dt>Severity</dt>
                <dd>
                  <Badge severity={report.severity} />
                </dd>
              </div>
              <div>
                <dt>Detected</dt>
                <dd>{formatDateTime(report.createdAt)}</dd>
              </div>
              <div>
                <dt>Clip length</dt>
                <dd>{formatDuration(report.durationSeconds)}</dd>
              </div>
              <div>
                <dt>Frames analyzed</dt>
                <dd>{report.framesAnalyzed}</dd>
              </div>
              <div>
                <dt>Potholes detected</dt>
                <dd>{report.potholesDetected}</dd>
              </div>
              <div>
                <dt>Peak confidence</dt>
                <dd>{formatConfidence(report.confidence)}</dd>
              </div>
              <div>
                <dt>Coordinates</dt>
                <dd>{coordinates}</dd>
              </div>
              <div>
                <dt>Detector</dt>
                <dd className="detector-id">{report.detector ?? 'Legacy detector (not recorded)'}</dd>
              </div>
            </dl>
            {mapHref && (
              <a className="map-link" href={mapHref} target="_blank" rel="noreferrer">
                Open location in Maps
                <Icon name="external" size={15} />
              </a>
            )}
          </section>
        </aside>
      </div>
    </main>
  )
}

function App() {
  const [reports, setReports] = useState<ReportView[]>([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [query, setQuery] = useState('')
  const [severity, setSeverity] = useState<SeverityFilter>('All')

  const load = useCallback(async (background = false) => {
    if (!background) setRefreshing(true)
    try {
      const data = await fetchReports()
      setReports(data.map(toReportView))
      setError(null)
      setUpdatedAt(new Date())
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Could not reach the backend.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    // Defer the first fetch so it is not a synchronous state update inside
    // the effect; the skeleton is already visible on first paint.
    const initial = window.setTimeout(() => void load(true), 0)
    const timer = window.setInterval(() => void load(true), POLL_INTERVAL_MS)
    return () => {
      window.clearTimeout(initial)
      window.clearInterval(timer)
    }
  }, [load])

  const selected = reports.find((report) => report.id === selectedId) ?? null

  const openReport = (report: ReportView) => {
    setSelectedId(report.id)
    window.scrollTo({ top: 0 })
  }

  const goToDashboard = () => {
    setSelectedId(null)
    window.scrollTo({ top: 0 })
  }

  const status = loading ? 'Connecting' : error ? 'Offline' : 'Live'
  const statusClass = loading ? 'status-pill--pending' : error ? 'status-pill--offline' : ''

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <button type="button" className="brand" onClick={goToDashboard} aria-label="Trackora dashboard">
            <BrandMark />
            <span className="brand-text">
              <strong>Trackora</strong>
              <span>Road intelligence</span>
            </span>
          </button>

          <div className="topbar-actions">
            <span className={`status-pill ${statusClass}`}>
              <span className="status-dot" />
              {status}
            </span>
            {updatedAt && <span className="updated-label">Updated {formatClock(updatedAt)}</span>}
            <button
              type="button"
              className="refresh-btn"
              onClick={() => void load()}
              disabled={refreshing}
              aria-label="Refresh reports"
            >
              <Icon name="refresh" size={16} className={refreshing ? 'spin' : undefined} />
              <span>{refreshing ? 'Refreshing' : 'Refresh'}</span>
            </button>
          </div>
        </div>
      </header>

      {selected ? (
        <ReportDetail report={selected} onBack={goToDashboard} />
      ) : (
        <Dashboard
          reports={reports}
          loading={loading}
          error={error}
          query={query}
          severity={severity}
          onQueryChange={setQuery}
          onSeverityChange={setSeverity}
          onClearFilters={() => {
            setQuery('')
            setSeverity('All')
          }}
          onOpen={openReport}
          onRefresh={() => void load()}
          refreshing={refreshing}
        />
      )}
    </div>
  )
}

export default App
