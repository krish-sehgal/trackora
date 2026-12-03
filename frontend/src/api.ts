const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8001').replace(/\/$/, '')

export type ApiDetection = {
  track_id?: number | null
  timestamp_seconds: number
  confidence: number
  bounding_box: {
    x: number
    y: number
    width: number
    height: number
  }
}

export type ApiReport = {
  evidence_timestamp?: number | null
  detector?: string | null
  id: number
  created_at: string
  latitude: number | null
  longitude: number | null
  duration_seconds: number
  frames_analyzed: number
  potholes_detected: number
  max_confidence: number
  severity: 'Low' | 'Medium' | 'High'
  thumbnail_url: string | null
  detections: ApiDetection[]
}

export async function fetchReports(limit = 50): Promise<ApiReport[]> {
  const response = await fetch(`${API_BASE_URL}/api/v1/reports?limit=${limit}`)
  if (!response.ok) {
    throw new Error(`The backend returned ${response.status}.`)
  }
  return (await response.json()) as ApiReport[]
}

export function mediaUrl(path: string | null): string | null {
  if (!path) return null
  return path.startsWith('http') ? path : `${API_BASE_URL}${path}`
}
