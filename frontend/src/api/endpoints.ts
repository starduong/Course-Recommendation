import { http } from './client'
import type {
  CompareResponse, RecMode, CipFamily, CipProgram, CipSearch, OnetOccupation, OnetSearch, SocMajor, CourseCard, CourseDetail, CourseStatus, DemoAccount, Facets, InteractionStatus, MyCourse, Paged, Profile,
  ProfileInput, ProfileOptions, RecResponse, TokenResponse, User,
} from '@/types'

const get = <T,>(url: string, params?: object) => http.get<T>(url, { params }).then((r) => r.data)

export const api = {
  // auth
  login: (email: string, password: string) => http.post<TokenResponse>('/api/auth/login', { email, password }).then((r) => r.data),
  register: (full_name: string, email: string, password: string) =>
    http.post<TokenResponse>('/api/auth/register', { full_name, email, password }).then((r) => r.data),
  demoAccounts: () => get<{ accounts: DemoAccount[]; demo_login_enabled: boolean; password_hint: string }>('/api/auth/demo-accounts'),
  demoLogin: (user_id: number) => http.post<TokenResponse>('/api/auth/demo-login', { user_id }).then((r) => r.data),
  me: () => get<User>('/api/auth/me'),
  updateMe: (full_name: string) => http.put<User>('/api/auth/me', { full_name }).then((r) => r.data),
  logout: () => http.post('/api/auth/logout').catch(() => undefined),

  // profile
  profile: () => get<Profile>('/api/me/profile'),
  saveProfile: (p: ProfileInput) => http.put<Profile>('/api/me/profile', p).then((r) => r.data),
  profileOptions: () => get<ProfileOptions>('/api/meta/profile-options'),
  cipFamilies: () => get<CipFamily[]>('/api/meta/taxonomy/cip/families'),
  cipByFamily: (family: string) => get<CipProgram[]>('/api/meta/taxonomy/cip', { family }),
  cipSearch: (q: string) => get<CipSearch>('/api/meta/taxonomy/cip/search', { q }),
  cipOne: (code: string) => get<CipProgram>(`/api/meta/taxonomy/cip/${code}`),
  socMajors: () => get<SocMajor[]>('/api/meta/taxonomy/soc-majors'),
  onetByMajor: (major: string) => get<OnetOccupation[]>('/api/meta/taxonomy/onet', { major }),
  onetSearch: (q: string) => get<OnetSearch>('/api/meta/taxonomy/onet/search', { q }),
  onetOne: (code: string) => get<OnetOccupation>(`/api/meta/taxonomy/onet/${code}`),

  // courses
  courses: (params: Record<string, string | number | undefined>) => get<Paged<CourseCard>>('/api/courses', params),
  facets: () => get<Facets>('/api/courses/facets'),
  course: (id: number) => get<CourseDetail>(`/api/courses/${id}`),

  // recommendation
  recommendations: (k = 10, mode?: RecMode) => get<RecResponse>('/api/recommendations', { k, mode }),
  compareModes: (k = 10) => get<CompareResponse>('/api/recommendations/compare', { k }),

  // learner data
  myCourses: (status?: InteractionStatus) => get<MyCourse[]>('/api/me/courses', { status }),
  enroll: (course_id: number, status: CourseStatus, rating?: number | null) =>
    http.post('/api/me/courses', { course_id, status, rating: rating ?? undefined }).then((r) => r.data),
  updateEnroll: (course_id: number, body: { status?: InteractionStatus; rating?: number }) =>
    http.patch(`/api/me/courses/${course_id}`, body).then((r) => r.data),
  unenroll: (course_id: number) => http.delete(`/api/me/courses/${course_id}`),
  save: (id: number) => http.put(`/api/me/saved/${id}`),
  unsave: (id: number) => http.delete(`/api/me/saved/${id}`),

  // admin
  adminUsers: (params: object) => get<Paged<AdminUser>>('/api/admin/users', params),
  adminUpdateUser: (id: number, body: { role?: string; is_active?: boolean }) => http.patch(`/api/admin/users/${id}`, body),
  adminCreateUser: (body: AdminUserCreate) => http.post<AdminUser>('/api/admin/users', body).then((r) => r.data),
  adminCreateCourse: (body: AdminCourseCreate) => http.post<AdminCourseCreated>('/api/admin/courses', body).then((r) => r.data),
  adminCourses: (params: object) => get<Paged<CourseCard & { vector_index: number; n_recommended: number; n_interactions: number }>>('/api/admin/courses', params),
  adminUpdateCourse: (id: number, is_active: boolean) => http.patch(`/api/admin/courses/${id}`, { is_active }),
  adminPerformance: () => get<PerfOverview>('/api/admin/performance'),
  adminBenchmark: (repeats: number) =>
    http.post<PerfBenchmark>('/api/admin/performance/benchmark', null, { params: { repeats }, timeout: 180_000 }).then((r) => r.data),
  adminActivity: (kind: 'recommendations', page: number) => get<Paged<Record<string, unknown>>>('/api/admin/activity', { kind, page }),
  health: () => get<{ status: string; database: { ok: boolean }; engine: { ready: boolean; error: string | null }; encoder: { ready: boolean } }>('/api/health'),
}

/** Thời gian từng bước của một lần gợi ý (ms) – khóa trong recommendation_runs.timings. */
export type PerfStepKey = 'runtime_ms' | 'context_ms' | 'markov_ms' | 'lexical_cells_ms' | 'lexical_xgb_ms' | 'semantic_cells_ms'
  | 'semantic_xgb_ms' | 'zscore_ms' | 'fusion_ms' | 'rerank_ms' | 'explain_ms' | 'post_ms'
export interface PerfRun { id: number; created_at: string; mode: string; n_history: number; has_profile: boolean; rank_ms: number; request_ms: number; steps: Record<PerfStepKey, number> }
export interface PerfRoute { method: string; route: string; n: number; p50: number; p95: number; max: number; errors: number; last_ms: number; last_at: string }
export interface PerfOverview {
  generated_at: string
  summary: { window: number; rank_p50: number | null; rank_p95: number | null; explain_p50: number | null; explain_p95: number | null; data_p50: number | null; data_p95: number | null; request_p50: number | null; request_p95: number | null; runs_1h: number; runs_24h: number; runs_total: number }
  runs: PerfRun[]
  by_history: { label: string; n: number; rank_p50: number | null; rank_p95: number | null }[]
  http: { routes: PerfRoute[]; buffer: number; buffer_max: number; since: string | null; per_minute: number[]; last_5min: { n: number; p50: number | null; p95: number | null; errors: number } }
  system: {
    engine: { version: string; courses: number; lam_max: number; mu: number; beta: number; loaded_at: string | null; load_s: number | null } | null
    engine_error: string | null
    encoder: { ready: boolean; model: string; load_s: number | null; error: string | null }
    db: { version: string; pgvector: string; size: string; courses: number; chunks: number; users: number; interactions: number; ping_ms: number }
    process: { uptime_s: number; python: string; platform: string; cpu_threads: number; blas_threads: number | null; pid: number }
  }
}
export interface PerfBenchmarkRow { key: string; label: string; user_id: number | null; n_history: number; has_profile: boolean; n_candidates: number; steps: Partial<Record<PerfStepKey, number>>; rank_ms: number; engine_ms: number; rank_p95: number }
export interface PerfBenchmark { rows: PerfBenchmarkRow[]; repeats: number; courses: number; model_version: string; took_s: number; measured_at: string }

export interface AdminUserCreate { full_name: string; email: string; password: string; role: 'user' | 'admin' }
export type CourseLevel = 'BEGINNER' | 'INTERMEDIATE' | 'ADVANCED' | 'MIXED'
/** Khóa học mới – 6 trường văn bản (tên, kỹ năng đạt được, mục tiêu, kỹ năng đầu vào, mô tả, nội dung) là 6 chunk của mô hình. */
export interface AdminCourseCreate {
  title: string; description: string; learning_objectives?: string; content?: string
  skills: string[]; required_skills: string[]; level: CourseLevel; domains: string[]; subdomains: string[]
  partner?: string; instructors?: string; language: string; duration_hours?: number; n_modules?: number
  series?: string; series_order?: number; is_active: boolean
}
export type AdminCourseCreated = CourseCard & {
  vector_index: number; n_recommended: number; n_interactions: number
  index: { model_version: string; chunks: string[]; bm25_terms: Record<string, number>; vector_dim: number }
}
export interface AdminUser {
  id: number; email: string; full_name: string; role: string; is_active: boolean; is_dataset_user: boolean
  dataset_user_id: number | null; created_at: string; last_login_at: string | null; n_interactions: number
}
