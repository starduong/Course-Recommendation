import { http } from './client'
import type {
  ActivityItem, Benchmark, CourseCard, CourseDetail, CourseStatus, Dashboard, DemoAccount, ExplanationsResponse, ExplanationsStatus, Facets, InteractionStatus, ManualTestReport, MyCourse, Paged, Preset, Profile,
  ProfileInput, ProfileOptions, RecResponse, Representation, SavedItem, SearchLogItem, SearchResponse, TokenResponse, User,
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
  changePassword: (current_password: string, new_password: string) =>
    http.put('/api/auth/me/password', { current_password, new_password }),
  logout: () => http.post('/api/auth/logout').catch(() => undefined),

  // profile
  profile: () => get<Profile>('/api/me/profile'),
  saveProfile: (p: ProfileInput) => http.put<Profile>('/api/me/profile', p).then((r) => r.data),
  representation: () => get<Representation>('/api/me/profile/representation'),
  profileOptions: () => get<ProfileOptions>('/api/meta/profile-options'),

  // courses
  courses: (params: Record<string, string | number | undefined>) => get<Paged<CourseCard>>('/api/courses', params),
  facets: () => get<Facets>('/api/courses/facets'),
  course: (id: number) => get<CourseDetail>(`/api/courses/${id}`),

  // search & recommendation
  search: (body: { query: string; k: number; mode: 'semantic' | 'keyword' | 'compare'; level?: string; domain?: string; exclude_learned?: boolean }) =>
    http.post<SearchResponse>('/api/search', body).then((r) => r.data),
  recommendations: (k = 10, preset?: string) => get<RecResponse>('/api/recommendations', { k, preset }),
  insights: (k = 10, preset?: string) => get<RecResponse>('/api/recommendations/insights', { k, preset }),
  presets: () => get<Preset[]>('/api/recommendations/presets'),
  explanations: (runId: number, ranks: string) =>
    get<ExplanationsResponse>(`/api/recommendations/${runId}/explanations`, { ranks }),
  explanationsStatus: () => get<ExplanationsStatus>('/api/recommendations/explanations/status'),
  benchmark: () => get<Benchmark>('/api/recommendations/benchmark'),

  // learner data
  myCourses: (status?: InteractionStatus) => get<MyCourse[]>('/api/me/courses', { status }),
  enroll: (course_id: number, status: CourseStatus, rating?: number | null) =>
    http.post('/api/me/courses', { course_id, status, rating: rating ?? undefined }).then((r) => r.data),
  updateEnroll: (course_id: number, body: { status?: InteractionStatus; rating?: number }) =>
    http.patch(`/api/me/courses/${course_id}`, body).then((r) => r.data),
  unenroll: (course_id: number) => http.delete(`/api/me/courses/${course_id}`),
  saved: () => get<SavedItem[]>('/api/me/saved'),
  save: (id: number) => http.put(`/api/me/saved/${id}`),
  unsave: (id: number) => http.delete(`/api/me/saved/${id}`),
  activity: (page = 1, event?: string) => get<Paged<ActivityItem>>('/api/me/activity', { page, page_size: 20, event }),
  searches: () => get<SearchLogItem[]>('/api/me/searches'),
  dashboard: () => get<Dashboard>('/api/me/dashboard'),

  // admin
  adminStats: () => get<AdminStats>('/api/admin/stats'),
  adminUsers: (params: object) => get<Paged<AdminUser>>('/api/admin/users', params),
  adminUpdateUser: (id: number, body: { role?: string; is_active?: boolean }) => http.patch(`/api/admin/users/${id}`, body),
  adminCourses: (params: object) => get<Paged<CourseCard & { vector_index: number; n_recommended: number; n_interactions: number }>>('/api/admin/courses', params),
  adminUpdateCourse: (id: number, is_active: boolean) => http.patch(`/api/admin/courses/${id}`, { is_active }),
  adminActivity: (kind: 'searches' | 'recommendations', page: number) => get<Paged<Record<string, unknown>>>('/api/admin/activity', { kind, page }),
  adminSystem: () => get<AdminSystem>('/api/admin/system'),
  adminReload: () => http.post<AdminSystem>('/api/admin/system/reload-engine').then((r) => r.data),
  adminManualTest: () => get<ManualTestReport>('/api/admin/manual-test'),
  health: () => get<{ status: string; database: { ok: boolean }; engine: { ready: boolean; error: string | null }; encoder: { ready: boolean } }>('/api/health'),
}

export interface AdminUser {
  id: number; email: string; full_name: string; role: string; is_active: boolean; is_dataset_user: boolean
  dataset_user_id: number | null; created_at: string; last_login_at: string | null; n_interactions: number
}

export interface AdminStats {
  users: { total: number; web: number; dataset: number; admins: number; with_profile_vector: number }
  courses: { total: number; active: number; by_level: { level: string; count: number }[] }
  interactions: { total: number; web: number; completed: number; not_learned: number }
  searches: { total: number; avg_latency_ms: number; by_day: { date: string; count: number }[]; top_queries: { query: string; count: number }[] }
  recommendations: { runs: number; avg_latency_ms: number; by_day: { date: string; count: number }[]; top_courses: { id: number; title: string; count: number }[] }
  events: { event_type: string; count: number }[]
}

export interface AdminSystem {
  database: { ok: boolean; info: string; name: string; server: string; vector_check_max_abs_diff: number | null }
  engine: { ok: boolean; error: string | null; loaded_at: number | null; manifest: Record<string, any> | null }
  encoder: { ready: boolean; model: string; error: string | null; load_seconds: number | null }
  parity: { method: string; split: string; 'nDCG@10': number; 'nDCG@10_notebook': number; 'HR@10': number; 'HR@10_notebook': number; MRR: number; MRR_notebook: number; 'abs_diff_nDCG@10': number }[] | null
  model_registry: { name: string; version: string; file_name: string; sha256: string; created_at: string }[]
}
