const BASE_URL = '/api/v1'

export interface ApiResponse<T> {
  data: T
  error?: string
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
    ...options,
  })

  if (!response.ok) {
    const error = await response.text()
    throw new Error(`API error ${response.status}: ${error}`)
  }

  return response.json()
}

export const api = {
  // Health
  getHealth: () => request<{ status: string; version: string }>('/health'),

  // Project
  getProject: () => request<Project>('/project'),

  // Runs
  getRuns: (params?: { limit?: number; offset?: number; status?: string; tag?: string }) => {
    const searchParams = new URLSearchParams()
    if (params?.limit) searchParams.set('limit', String(params.limit))
    if (params?.offset) searchParams.set('offset', String(params.offset))
    if (params?.status) searchParams.set('status', params.status)
    if (params?.tag) searchParams.set('tag', params.tag)
    return request<RunListResponse>(`/runs?${searchParams}`)
  },

  getRun: (runId: string) => request<RunDetail>(`/runs/${runId}`),

  getRunMetrics: (runId: string) => request<Metric[]>(`/runs/${runId}/metrics`),

  getRunArtifacts: (runId: string) => request<Artifact[]>(`/runs/${runId}/artifacts`),

  getRunFiles: (runId: string) => request<FileChange[]>(`/runs/${runId}/files`),

  getRunLogs: (runId: string, params?: {stream?: string; offset?: number; limit?: number; tail?: number; search?: string}) => {
    const sp = new URLSearchParams()
    if (params?.stream) sp.set('stream', params.stream)
    if (params?.offset) sp.set('offset', String(params.offset))
    if (params?.limit) sp.set('limit', String(params.limit))
    if (params?.tail) sp.set('tail', String(params.tail))
    if (params?.search) sp.set('search', params.search)
    return request<LogContent>(`/runs/${runId}/logs?${sp}`)
  },

  // Compare
  compareRuns: (ids: string[]) => request<CompareResponse>(`/compare?ids=${ids.join(',')}`),

  // Reports
  getWeeklyReport: (params?: { from?: string; to?: string; tag?: string; format?: 'markdown' | 'json' | 'html' }) => {
    const searchParams = new URLSearchParams()
    if (params?.from) searchParams.set('from_date', params.from)
    if (params?.to) searchParams.set('to_date', params.to)
    if (params?.tag) searchParams.set('tag', params.tag)
    if (params?.format) searchParams.set('format', params.format)
    return request<ReportResponse>(`/reports/weekly?${searchParams}`)
  },

  // Notes
  addNote: (runId: string, body: string, kind: string = 'general') =>
    request<Note>(`/runs/${runId}/notes`, {
      method: 'POST',
      body: JSON.stringify({ body, kind }),
    }),

  updateNote: (noteId: string, body: string) =>
    request<Note>(`/notes/${noteId}`, {
      method: 'PATCH',
      body: JSON.stringify({ body }),
    }),

  deleteNote: (noteId: string) =>
    request<{ status: string }>(`/notes/${noteId}`, { method: 'DELETE' }),

  // Tags
  addTag: (runId: string, tag: string) =>
    request<{ status: string }>(`/runs/${runId}/tags`, {
      method: 'POST',
      body: JSON.stringify({ tag }),
    }),

  removeTag: (runId: string, tag: string) =>
    request<{ status: string }>(`/runs/${runId}/tags/${tag}`, { method: 'DELETE' }),

  // Settings
  getSettings: () => request<Settings>('/settings'),

  // Research groups
  getGroups: () => request<{ data: ExperimentGroup[]; pagination: any }>('/groups'),
  getGroup: (id: string) => request<ExperimentGroup>(`/groups/${id}`),
  createGroup: (data: {name: string; group_type?: string}) =>
    request<any>('/groups', { method: 'POST', body: JSON.stringify(data) }),
  updateGroup: (id: string, data: any) =>
    request<any>(`/groups/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteGroup: (id: string) =>
    request<any>(`/groups/${id}`, { method: 'DELETE' }),
  addRunToGroup: (groupId: string, runId: string) =>
    request<any>(`/groups/${groupId}/runs/${runId}`, { method: 'POST' }),
  removeRunFromGroup: (groupId: string, runId: string) =>
    request<any>(`/groups/${groupId}/runs/${runId}`, { method: 'DELETE' }),

  // Research decisions
  getDecisions: () => request<{ data: ResearchDecision[]; pagination: any }>('/decisions'),
  getDecision: (id: string) => request<ResearchDecision>(`/decisions/${id}`),
  createDecision: (data: {question: string; decision: string}) =>
    request<any>('/decisions', { method: 'POST', body: JSON.stringify(data) }),
  updateDecision: (id: string, data: any) =>
    request<any>(`/decisions/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteDecision: (id: string) =>
    request<any>(`/decisions/${id}`, { method: 'DELETE' }),
  linkEvidence: (decisionId: string, runId: string) =>
    request<any>(`/decisions/${decisionId}/evidence/${runId}`, { method: 'POST' }),
  unlinkEvidence: (decisionId: string, runId: string) =>
    request<any>(`/decisions/${decisionId}/evidence/${runId}`, { method: 'DELETE' }),

  // Failure memory
  getFailures: () => request<{ data: FailureMemory[]; pagination: any }>('/failures'),
  getFailure: (id: string) => request<FailureMemory>(`/failures/${id}`),
  createFailure: (data: {category: string; root_cause?: string; run_id?: string}) =>
    request<any>('/failures', { method: 'POST', body: JSON.stringify(data) }),
  updateFailure: (id: string, data: any) =>
    request<any>(`/failures/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteFailure: (id: string) =>
    request<any>(`/failures/${id}`, { method: 'DELETE' }),

  // Privacy
  getPrivacySummary: () => request<PrivacySummary>('/privacy/summary'),
  getArtifactPrivacy: (artifactId: string) => request<Artifact>(`/artifacts/${artifactId}/privacy`),
  scanPrivacy: (runId: string, force?: boolean) => request<{results: any[]}>('/privacy/scan', {
    method: 'POST',
    body: JSON.stringify({ run_id: runId, force: force || false }),
  }),

  // Storage
  getStorageStats: () => request<StorageStats>('/storage/stats'),
  runGcDryRun: () => request<GCPlan>('/storage/gc-plan', {
    method: 'POST',
    body: JSON.stringify({}),
  }),
  runGc: () => request<{removed_count: number}>('/storage/gc', {
    method: 'POST',
    body: JSON.stringify({ confirm: true }),
  }),
  runVacuum: () => request<{status: string; freed_bytes?: number}>('/storage/vacuum', { method: 'POST', body: JSON.stringify({ confirm: true }) }),
  getOrphans: () => request<OrphanReport>('/storage/orphans'),

  // Doctor
  getDoctor: () => request<DoctorResponse>('/doctor'),
}

// Type definitions
export interface Project {
  id: string
  name: string
  root_path: string
  schema_version: number
}

export interface RunSummary {
  id: string
  name: string | null
  status: string
  display_command: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  exit_code: number | null
  tags: string[]
  headline_metrics: Record<string, number>
}

export interface RunListResponse {
  runs: RunSummary[]
  total: number
  limit: number
  offset: number
}

export interface GitInfo {
  branch: string | null
  commit_sha: string | null
  commit_subject: string | null
  repository_dirty: boolean | null
  remote_url_redacted: string | null
}

export interface EnvironmentInfo {
  python_version: string | null
  platform: string | null
  architecture: string | null
  hostname_hash: string | null
  installed_packages: { name: string; version: string }[] | null
  hardware: Record<string, unknown> | null
  gpu: Record<string, unknown> | null
}

export interface Metric {
  id: string
  name: string
  numeric_value: number | null
  text_value: string | null
  step: number | null
  epoch: number | null
  unit: string | null
  direction: string | null
  source_type: string
  source_reference: string | null
  confidence: number | null
}

export interface Artifact {
  id: string
  original_relative_path: string
  size_bytes: number
  mime_type: string | null
  artifact_kind: string
  storage_mode: string
  role: string | null
  change_type: string | null
  // Privacy fields
  classification: string | null
  content_risk: string | null
  scan_status: string | null
  policy_decision: string | null
  decision_reason: string | null
}

export interface FileChange {
  id: string
  relative_path: string
  change_type: string
  before_fingerprint: string | null
  after_fingerprint: string | null
}

export interface Note {
  id: string
  run_id: string | null
  kind: string
  body: string
  created_at: string
  updated_at: string | null
}

export interface RunDetail {
  id: string
  name: string | null
  status: string
  command_json: string | null
  display_command: string | null
  cwd: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  exit_code: number | null
  parent_run_id: string | null
  replay_of_run_id: string | null
  resource_summary: Record<string, unknown> | null
  capture_warnings: string[] | null
  git: GitInfo | null
  environment: EnvironmentInfo | null
  metrics: Metric[]
  artifacts: Artifact[]
  file_changes: FileChange[]
  notes: Note[]
  tags: string[]
  phase?: string
  owner_pid?: number
  metric_series?: MetricSeriesDTO[]
}

export interface CompareResponse {
  runs: RunDetail[]
  comparison?: {
    schema_version?: number
    command_diff?: { status: string; [key: string]: unknown } | null
    git_diff?: { status: string; [key: string]: unknown } | null
    environment_diff?: { status: string; [key: string]: unknown } | null
    resource_diff?: { status: string; [key: string]: unknown } | null
    scalar_metric_diff?: { key: string; name: string; status: string; left_value?: number | null; right_value?: number | null; delta: number | null; [key: string]: unknown }[]
    series_diff?: { key: string; name: string; status: string; aligned_points?: any[]; left_only_points?: any[]; right_only_points?: any[]; [key: string]: unknown }[]
    conflict_diff?: unknown[]
    file_diff?: { path: string; status: string; [key: string]: unknown }[]
    artifact_diff?: { path: string; status: string; [key: string]: unknown }[]
    privacy_diff?: { path: string; status: string; [key: string]: unknown }[]
    notes_tags_diff?: { status: string; [key: string]: unknown }[]
    lineage_diff?: { status: string; [key: string]: unknown } | null
    research_decision_diff?: { status: string; [key: string]: unknown }[]
    warnings?: string[]
  }
}

export interface ReportResponse {
  report_type: string
  start_date: string | null
  end_date: string | null
  format: string
  content: string
}

export interface Settings {
  project_name: string
  project_root: string
  ignore_patterns: string[]
  artifact_max_bytes: number
  redact_logs: boolean
  language: string
  host: string
  port: number
}

// Research feature types
export interface ExperimentGroup {
  id: string
  name: string
  group_type: string
  description: string | null
  member_count?: number
  members?: { run_id: string; role: string | null }[]
}

export interface ResearchDecision {
  id: string
  question: string
  decision: string
  rationale: string | null
  status: string
  created_at: string
  evidence?: { run_id: string; type: string }[]
}

export interface FailureMemory {
  id: string
  title: string | null
  run_id: string | null
  category: string
  symptom: string | null
  root_cause: string | null
  attempt: string | null
  result: string | null
  retry_condition: string | null
  status: string
  created_at: string
  updated_at: string | null
}

// Streaming log response - matches backend LogsResponse DTO
export interface LogContent {
  run_id: string
  stream: string
  lines: string[]
  matches?: { line_number: number; text: string; match_position: number }[]
  offset: number
  limit: number
  returned: number
  total_lines: number
  has_more: boolean
  next_offset: number
  writing: boolean
  finalized: boolean
  source?: string
  warnings: string[]
}

// Metric series DTO
export interface MetricSeriesDTO {
  series_id: string
  name: string
  unit: string | null
  direction: string | null
  value_type: string
  point_count: number
}

// Metric selection result
export interface FinalMetricSelection {
  name: string
  final_value: number | null
  final_text: string | null
  final_step: number | null
  final_epoch: number | null
  point_count: number
  has_conflicts: boolean
  selection_reason: string
}

// Storage stats - matches backend StorageService.stats()
export interface StorageStats {
  schema_version: number
  generated_at: string
  project_root: string
  project_name: string | null
  db_path: string
  db_size_bytes: number
  object_count: number
  total_size: number
  referenced_objects: number
  unreferenced_objects: number
  missing_objects: number
  orphan_database_records: number
  reclaimable_size: number
  running_run_count: number
  objects_by_kind: Record<string, number>
  objects_by_reference_type: { referenced: number; unreferenced: number; missing: number }
  warnings: string[]
}

// Privacy summary
export interface PrivacySummary {
  schema_version: number
  total_artifacts: number
  by_decision: Record<string, number>
  by_risk: Record<string, number>
  by_run: { run_id: string; total: number; secrets_found: number; blocked: number }[]
}

// GC Plan
export interface GCPlan {
  schema_version: number
  candidate_objects: { object_id: string; checksum: string; path: string; size: number; reason: string }[]
  protected_objects: { object_id: string; checksum: string; path: string; size: number; reason: string }[]
  missing_objects: { checksum: string; artifact_id?: string }[]
  reclaimable_size: number
  running_run_count: number
  safe_to_execute: boolean
  reasons: string[]
}

// Orphan Report
export interface OrphanReport {
  schema_version: number
  generated_at: string
  unreferenced_objects: { kind: string; object_id: string; checksum: string; size: number; safe_action: string }[]
  missing_objects: { kind: string; object_id: string; checksum: string; record_id?: string; reason: string; safe_action: string }[]
  orphan_artifact_records: { kind: string; record_id: string; path: string; reason: string; safe_action: string }[]
  orphan_run_object_references: { kind: string; record_id: string; artifact_id?: string; reason: string; safe_action: string }[]
  orphan_export_references: { kind: string; reason: string; safe_action: string }[]
  orphan_log_references: { kind: string; record_id: string; artifact_id?: string; reason: string; safe_action: string }[]
  stale_temporary_objects: { kind: string; path: string; size: number; safe_action: string }[]
  summary: { total_issues: number }
}

// Doctor response
export interface DoctorCheck {
  code: string
  status: string
  message: string
  details?: string
  repairable?: boolean
}

export interface DoctorResponse {
  schema_version: number
  generated_at: string
  overall_status: string
  checks: DoctorCheck[]
  warnings: string[]
}
