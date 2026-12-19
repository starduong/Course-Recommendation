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
  socMajors: () => get<SocMajor[]>('/api/meta/taxonomy/soc-majors'),
  onetByMajor: (major: string) => get<OnetOccupation[]>('/api/meta/taxonomy/onet', { major }),
  onetSearch: (q: string) => get<OnetSearch>('/api/meta/taxonomy/onet/search', { q }),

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
  adminCourses: (params: object) => get<Paged<CourseCard & { vector_index: number; n_recommended: number; n_interactions: number }>>('/api/admin/courses', params),
  adminUpdateCourse: (id: number, is_active: boolean) => http.patch(`/api/admin/courses/${id}`, { is_active }),
  adminActivity: (kind: 'recommendations', page: number) => get<Paged<Record<string, unknown>>>('/api/admin/activity', { kind, page }),
  health: () => get<{ status: string; database: { ok: boolean }; engine: { ready: boolean; error: string | null }; encoder: { ready: boolean } }>('/api/health'),
}

export interface AdminUser {
  id: number; email: string; full_name: string; role: string; is_active: boolean; is_dataset_user: boolean
  dataset_user_id: number | null; created_at: string; last_login_at: string | null; n_interactions: number
}
