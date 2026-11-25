export type Role = 'user' | 'admin'

export interface User {
  id: number
  email: string
  full_name: string
  role: Role
  is_active: boolean
  is_dataset_user: boolean
  dataset_user_id: number | null
  created_at: string
  last_login_at: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface Profile {
  field_of_study: string | null
  interests: string[]
  career_goal: string | null
  learning_history_note: string | null
  /** Knowledge & Skills: tổng hợp từ ky_nang_dat_duoc của các khóa đã học (chỉ đọc). */
  knowledge: Knowledge
  onboarding_completed: boolean
  profile_text: string | null
  has_vector: boolean
  vector_model: string | null
  vector_dim: number | null
  vector_updated_at: string | null
  completeness: number
  missing_fields: string[]
  updated_at: string | null
  n_history: number
}

export interface KnowledgeSkill {
  name: string
  n_courses: number
  completed: boolean
  courses: { id: number; title: string; status: CourseStatus }[]
}

export interface Knowledge {
  source: string
  skills: KnowledgeSkill[]
  n_skills: number
  n_learned_courses: number
  n_courses_without_skills: number
}

export type ProfileInput = Omit<Profile,
  'profile_text' | 'has_vector' | 'vector_model' | 'vector_dim' | 'vector_updated_at' | 'completeness' |
  'missing_fields' | 'updated_at' | 'n_history' | 'onboarding_completed' | 'knowledge'> & { onboarding_completed?: boolean }

export interface ProfileOptions {
  interests: string[]
  fields_of_study: string[]
  career_goals: string[]
  levels: string[]
}

export interface Representation {
  profile_text: string | null
  has_vector: boolean
  model: string
  dim: number
  norm: number
  preview: number[]
  instruction: string
  updated_at?: string
  nearest: { id: number; title: string; level: string | null; cosine: number }[]
}

/** Trạng thái "đã học" (dùng cho gợi ý). */
export type CourseStatus = 'in_progress' | 'completed'
/** Trạng thái lưu trong interactions; not_learned = bản ghi được giữ nhưng xem như chưa học. */
export type InteractionStatus = CourseStatus | 'not_learned'
export type MethodGroup = 'CF' | 'CBF' | 'Baseline'

export interface CourseCard {
  id: number
  course_key: string
  slug: string
  title: string
  description: string | null
  level: string | null
  domain: string | null
  subdomain: string | null
  specialization: string | null
  series: string | null
  series_order: number | null
  partner: string | null
  duration_hours: number | null
  rating: number | null
  rating_count: number | null
  enrollment_count: number | null
  learners_in_data: number
  skills: string[]
  is_saved: boolean
  status: CourseStatus | null
  is_active: boolean
}

export interface CourseModule { title: string; description: string | null; lessons: string[] }

export interface CourseDetail extends CourseCard {
  content: string | null
  n_modules: number | null
  n_lessons: number | null
  learning_objectives: string | null
  required_skills: string[]
  recommended_background: string | null
  prerequisite_raw: string | null
  prerequisite_source: string | null
  instructors: string | null
  language: string | null
  review_count: number | null
  in_specialization: boolean
  rating_user: number | null
  predecessor: CourseCard | null
  series_courses: CourseCard[]
  similar: { cosine: number; course: CourseCard }[]
  next_courses: { probability: number; course: CourseCard }[]
  modules: CourseModule[]
}

export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Facet { value: string; count: number }
export interface Facets { domains: Facet[]; subdomains: Facet[]; levels: Facet[]; series: Facet[]; skills: Facet[] }

export type ComponentKey = 'bm25' | 'bge' | 'ho_so' | 'ncf' | 'chuyen' | 'pho_bien'

export interface ComponentScore {
  weight: number
  raw: number
  z: number
  contribution: number
  label: string
  group: MethodGroup
}

export interface Reason { component: ComponentKey; contribution: number; text: string; evidence?: Record<string, string | number> }

/** Giải thích bằng LLM (Gemini) – chỉ diễn đạt lại dữ kiện engine đã tính. */
export type ExplanationSource = 'cache' | 'llm' | 'template' | 'pending'
export interface LlmExplanation {
  rank: number
  course_id: number
  source: ExplanationSource
  summary: string | null
  bullets: string[]
  model: string | null
  reason: string | null
}
export interface ExplanationsResponse {
  run_id: number
  enabled: boolean
  model: string
  prompt_version: string
  items: LlmExplanation[]
  pending: boolean
  latency_ms: number
}
export interface ExplanationsStatus {
  enabled: boolean
  model: string
  fallback_model: string | null
  batch_size: number
  timeout_s: number
  deadline_s: number
  rpm_limit_per_model: number
  prompt_version: string
  stats: Record<string, number>
  faithfulness_rate: number | null
  latency_ms: { n: number; p50: number | null; p95: number | null }
  circuit_open: string[]
}

export interface RecItem {
  course_id: string
  rank: number
  position_before_rerank: number
  score: number
  match_percentile: number
  components: Record<ComponentKey, ComponentScore>
  reasons: Reason[]
  skills_to_gain: string[]
  interests_matched: string[]
  missing_prerequisite_skills: string[]
  profile_similarity: number | null
  profile_percentile: number | null
  career_alignment: { cosine: number; percentile: number; level: 'Cao' | 'Trung bình' | 'Thấp' } | null
  context?: { next_in_series: boolean; series: string | null; series_order: number | null; level: string | null; n_history: number }
  course: CourseCard
}

export interface Preset {
  key: string
  label: string
  val_ndcg10: number | null
  test_ndcg10?: number
  weights: Partial<Record<ComponentKey, number>>
  default: boolean
  components: Record<string, { label: string; group: string }>
}

export interface CourseRef { idx: number; id: number; course_id: string; title: string; value: number }

export interface Insights {
  learner_representation: {
    profile_text: string
    vector_dim: number
    vector_norm: number
    vector_preview: number[]
    model: string
    history: { idx: number; id: number; course_id: string; title: string; date: string; recency_weight: number }[]
  }
  retrieval: { note: string; by_profile: CourseRef[]; by_history_semantic: CourseRef[] }
  components: Record<ComponentKey, {
    label: string; group: string; weight: number; active: boolean
    mean: number; std: number; min: number; max: number; top: CourseRef[]
  }>
  ranking: {
    idx: number; id: number; course_id: string; title: string; score: number
    z: Record<ComponentKey, number>; contribution: Record<ComponentKey, number>
    status: 'selected' | 'filtered' | 'below_cutoff'; filter_reason: string | null
  }[]
  filtered: { idx: number; id: number; course_id: string; title: string; position: number; reason: string; score: number }[]
}

export interface RecResponse {
  items: RecItem[]
  n_candidates: number
  n_history: number
  n_filtered_prereq: number
  weights: Partial<Record<ComponentKey, number>>
  active_components: ComponentKey[]
  timings: Record<string, number>
  cold_start: boolean
  has_profile_vector: boolean
  ncf_available: boolean
  preset: Omit<Preset, 'default' | 'components'>
  experiment: { name: string; val_ndcg10: number; test_ndcg10: number; test_hr10: number; test_mrr: number }
  run_id?: number
  llm_explanations?: { enabled: boolean; batch_size: number; model: string | null }
  insights?: Insights
}

export interface SearchResponse {
  query: string
  mode: 'semantic' | 'keyword' | 'compare'
  model: string
  latency_ms: number
  n_candidates: number
  semantic?: { results: { rank: number; similarity: number; course: CourseCard }[]; encode_ms: number; retrieval_ms: number; vector_dim: number; vector_preview: number[] }
  keyword?: { results: { rank: number; bm25: number; course: CourseCard }[]; retrieval_ms: number }
}

export interface MyCourse { course: CourseCard; status: InteractionStatus; rating: number | null; date: string; source: 'dataset' | 'web'; updated_at: string }
export interface SavedItem { course: CourseCard; saved_at: string }
export interface ActivityItem { id: number; event_type: string; label: string; course_id: number | null; course_title: string | null; detail: string | null; created_at: string }
export interface SearchLogItem { id: number; query: string; mode: string; n_results: number; created_at: string }

export interface Dashboard {
  profile: Pick<Profile, 'field_of_study' | 'interests' | 'career_goal' | 'completeness' | 'missing_fields' | 'has_vector' | 'onboarding_completed'>
  stats: { suitable_courses: number; history: number; completed: number; in_progress: number; saved: number; searches: number }
  recommendations: RecItem[]
  cold_start: boolean
  history_domains: { name: string; count: number }[]
  skills_acquired: { name: string; count: number }[]
  n_skills_acquired: number
  in_progress: MyCourse[]
  saved: SavedItem[]
  recent_searches: SearchLogItem[]
  recent_activity: ActivityItem[]
}

export interface DemoAccount { user_id: number; email: string; full_name: string; field_of_study: string; career_goal: string; interests: string; n_history: number }

export interface BenchmarkRow {
  name: string; group: MethodGroup | 'Hybrid'; notebook_name: string; component?: ComponentKey | null
  'HR@5': number; 'HR@10': number; 'HR@20': number; 'nDCG@10': number; MRR: number
}
export interface Benchmark { source: string; groups: Record<string, string>; methods: BenchmarkRow[]; hybrid: BenchmarkRow }

export interface ManualTestCase {
  case: number; user_id: number; email: string; dataset_user_id: number | null
  course_id: number; course_key: string; course_title: string
  interaction: { status: InteractionStatus; date: string; source: string; dataset_split: string | null; rating: number | null } | null
  treated_as_learned: boolean; n_history: number; n_candidates: number; top_n: number
  in_top_n: boolean; rank: number | null; position_before_rerank: number | null; filtered_reason: string | null
  score: number | null; active_components: string[]; reasons: string[]
  top: { rank: number; course_id: number; title: string; score: number }[]
  error?: string
}
export interface ManualTestReport { enabled: boolean; top_n: number; preset: string; cases: ManualTestCase[] }
