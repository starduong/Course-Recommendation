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

export interface IscedField { code: string; name: string; narrow_code: string; narrow_name: string; broad_code: string; broad_name: string }
export interface OnetOccupation { code: string; title: string; soc_major: string; soc_major_name: string | null; description: string | null }
export interface SocMajor { code: string; name: string }
export type TaxonomyMatch = 'rule' | 'exact_name' | 'exact_title' | 'alt_title' | 'dataset_map' | 'code' | 'lexical' | 'semantic' | 'soc_major' | 'browse' | 'user_pick'
interface Candidate { match: TaxonomyMatch; match_label: string; score: number; via: string | null; needs_review: boolean }
export type IscedCandidate = IscedField & Candidate
export type OnetCandidate = OnetOccupation & Candidate
export interface IscedSearch { query: string; items: IscedCandidate[]; semantic_used: boolean }
export interface OnetSearch { query: string; items: OnetCandidate[]; soc_majors: (SocMajor & { match: TaxonomyMatch; match_label: string; needs_review: boolean })[]; semantic_used: boolean }

/** Ngành → ISCED-F 2013, mục tiêu → O*NET-SOC 2019 (docs/TAXONOMY.md). */
export interface ProfileTaxonomy {
  available: boolean
  field_isced?: IscedField | null
  field_input?: string | null
  field_match?: TaxonomyMatch | null
  field_match_label?: string | null
  /** ok = có mã; legacy_text = chữ cũ chưa có mã (cần chọn lại); empty */
  field_state?: 'ok' | 'legacy_text' | 'empty'
  career_onet?: OnetOccupation | null
  career_soc_major?: SocMajor | null
  career_input?: string | null
  career_match?: TaxonomyMatch | null
  career_match_label?: string | null
  career_state?: 'ok' | 'legacy_text' | 'empty'
}

export interface Profile {
  field_of_study: string | null
  interests: string[]
  career_goal: string | null
  taxonomy: ProfileTaxonomy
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
  'missing_fields' | 'updated_at' | 'n_history' | 'onboarding_completed' | 'knowledge' | 'taxonomy'> & {
  onboarding_completed?: boolean
  field_isced_code?: string | null
  field_input?: string | null
  field_match?: TaxonomyMatch | null
  career_onet_code?: string | null
  career_soc_major?: string | null
  career_input?: string | null
  career_match?: TaxonomyMatch | null
}

export interface ProfileOptions {
  interests: string[]
  fields_of_study: string[]
  career_goals: string[]
  popular_fields: { code: string; name: string; count: number }[]
  popular_careers: { code: string; title: string; soc_major: string; count: number }[]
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
  chunks?: { key: string; label: string; text: string; dim: number; preview: number[] }[]
}

/** Trạng thái "đã học" (dùng cho gợi ý). */
export type CourseStatus = 'in_progress' | 'completed'
/** Trạng thái lưu trong interactions; not_learned = bản ghi được giữ nhưng xem như chưa học. */
export type InteractionStatus = CourseStatus | 'not_learned'
export type MethodGroup = 'cf' | 'lexical' | 'semantic'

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
  modules: CourseModule[]
}

export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Facet { value: string; count: number }
export interface Facets { domains: Facet[]; subdomains: Facet[]; levels: Facet[]; series: Facet[]; skills: Facet[] }

export type ComponentKey = 'itemknn' | 'bpr' | 'ncf' | 'lexical' | 'semantic'
export type RecMode = 'hybrid' | 'cf' | 'lexical' | 'semantic'

export interface ComponentScore {
  weight: number
  raw: number
  z: number
  contribution: number
  label: string
  group: MethodGroup
}

/** Bằng chứng của một cặp chunk (từ vựng / ngữ nghĩa): chunk truy vấn (khóa đã học hoặc hồ sơ) × chunk của khóa gợi ý. */
export interface PairEvidence {
  family: 'lexical' | 'semantic'; side: 'course' | 'profile'; query_chunk: string; doc_chunk: string
  query_label: string; doc_label: string; coef: number; z: number; contribution: number; doc_snippet?: string
  from_course?: string; from_course_key?: string; aggregation?: string; terms?: string[]; bm25?: number; cosine?: number
  top_percent?: number; profile_text?: string; query_snippet?: string
}
export interface Reason { component: ComponentKey; contribution: number; text: string; evidence?: Record<string, unknown> & Partial<PairEvidence> }

export interface RecItem {
  course_id: string
  rank: number
  position_before_rerank: number
  score: number
  match_percentile: number
  components: Partial<Record<ComponentKey, ComponentScore>>
  groups: Partial<Record<MethodGroup, number>>
  reasons: Reason[]
  skills_to_gain: string[]
  interests_matched: string[]
  missing_prerequisite_skills: string[]
  profile_similarity: number | null
  profile_percentile: number | null
  career_alignment: { cosine: number; percentile: number; level: 'Cao' | 'Trung bình' | 'Thấp' } | null
  context?: { next_in_series: boolean; series: string | null; series_order: number | null; level: string | null; n_history: number }
  /** Khóa này được đưa vào THAY CHO một khóa bị chặn (chuỗi: bước kế tiếp; kỹ năng: khóa bắc cầu dạy kỹ năng còn thiếu). */
  substitute_for: RecSubstitute | null
  level: string | null
  course: CourseCard
}

export interface RecSubstitute { idx: number; course_id: string; title: string; kind: 'chain' | 'skills'; reason: string; skills_covered: string[] }

export interface RerankInfo {
  apply_prereq: boolean; level_order: boolean; pool: number; prereq_min_coverage: number; n_known_skills: number; user_level: string | null
  blocked: { hidden: number; chain: number; skills: number; duplicate: number }; substituted: number; complete_scan: boolean
}

export interface NotebookRef { val_ndcg10: number; test_ndcg10: number; test_hr10: number; test_mrr: number }
/** Một chế độ gợi ý: hybrid (Lai CombSUM) hoặc 1 trong 3 mô hình đi kèm. */
export interface Preset {
  key: RecMode
  label: string
  notebook_name?: string
  val_ndcg10: number | null
  test_ndcg10?: number | null
  test_hr10?: number | null
  test_mrr?: number | null
  notebook_coursera?: NotebookRef | null
  weights: Partial<Record<ComponentKey, number>>
  default: boolean
  components: Record<string, { label: string; group: string }>
  model_version?: string | null
}

export interface CourseRef { idx: number; id: number; course_id: string; title: string; value: number }

export interface Insights {
  learner_representation: {
    profile_chunks: { key: string; label: string; text: string; has_vector: boolean }[]
    vector_dim: number
    model: string
    cf_mode: 'trained' | 'fold_in' | 'none'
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
    level: string | null; final_rank: number | null
    status: 'selected' | 'filtered' | 'level_deferred' | 'below_cutoff'; filter_reason: string | null
  }[]
  filtered: {
    idx: number; id: number; course_id: string; title: string; position: number; reason: string; score: number
    kind: 'hidden' | 'chain' | 'skills' | 'duplicate'; missing_skills: string[]; replaced_by: string | null
  }[]
  fusion: Record<'lexical' | 'semantic', { side: 'course' | 'profile'; query: string; doc: string; query_label: string; doc_label: string; agg: string | null; coef: number; active: boolean }[]>
  model_version: string
}

export interface RecResponse {
  mode: RecMode
  cf_mode: 'trained' | 'fold_in' | 'none'
  has_profile: boolean
  profile_chunks: string[]
  items: RecItem[]
  n_candidates: number
  n_history: number
  n_filtered_prereq: number
  rerank: RerankInfo
  /** Tầng xếp hạng 2 đã áp (hgb = GBDT đơn điệu; null: CombSUM tầng 1 – chế độ khác hoặc người chưa có lịch sử). */
  ranker: 'hgb' | 'logistic' | null
  diversity: { mmr_lambda: number; pool: number; ils: number } | null
  weights: Partial<Record<ComponentKey, number>>
  active_components: ComponentKey[]
  timings: Record<string, number>
  cold_start: boolean
  has_profile_vector: boolean
  ncf_available: boolean
  preset: Omit<Preset, 'default' | 'components'>
  experiment: { name: string; notebook_name: string; model_version: string | null; val_ndcg10: number | null; test_ndcg10: number | null; test_hr10: number | null; test_mrr: number | null; notebook_coursera: NotebookRef | null }
  run_id?: number
  insights?: Insights
}


export interface MyCourse { course: CourseCard; status: InteractionStatus; rating: number | null; date: string; source: 'dataset' | 'web'; updated_at: string }
export interface SavedItem { course: CourseCard; saved_at: string }
export interface ActivityItem { id: number; event_type: string; label: string; course_id: number | null; course_title: string | null; detail: string | null; created_at: string }

export interface Dashboard {
  profile: Pick<Profile, 'field_of_study' | 'interests' | 'career_goal' | 'completeness' | 'missing_fields' | 'has_vector' | 'onboarding_completed'>
  stats: { suitable_courses: number; history: number; completed: number; in_progress: number; saved: number }
  recommendations: RecItem[]
  cold_start: boolean
  history_domains: { name: string; count: number }[]
  skills_acquired: { name: string; count: number }[]
  n_skills_acquired: number
  in_progress: MyCourse[]
  saved: SavedItem[]
  recent_activity: ActivityItem[]
}

export interface DemoAccount { user_id: number; email: string; full_name: string; field_of_study: string; career_goal: string; interests: string; n_history: number }

export interface BenchmarkRow {
  key: string; name: string; group: 'Hybrid' | 'CF' | 'Lexical' | 'Semantic' | 'Baseline'
  'val_nDCG@10': number; 'nDCG@10': number; 'HR@10': number; 'HR@5': number; MRR: number
  by_group: Record<string, number>; notebook_coursera: NotebookRef | null
}
export interface Benchmark {
  source: string; notebook_source: string; model_version: string | null; protocol: string
  groups_n: Record<string, number>; methods: BenchmarkRow[]
  paired: { a: string; b: string; diff: number; ci95: [number, number]; significant: boolean }[]
}
export interface CompareResponse {
  k: number; model_version: string
  lists: Record<RecMode, { rank: number; score: number; groups: Partial<Record<MethodGroup, number>>; course: CourseCard }[]>
  overlap_with_hybrid: Record<'cf' | 'lexical' | 'semantic', number>
}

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
