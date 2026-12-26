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

/** Ngành CIP 2020 (NCES), mã 6 chữ số; thứ bậc family (2 số) › series (4 số). definition chỉ có ở kết quả tìm / hồ sơ. */
export interface CipProgram { code: string; title: string; series_code: string; series_title: string; family_code: string; family_title: string; definition?: string; /** Chỉ ở chi tiết 1 mã: định nghĩa đã bổ sung từ đâu (null = bản gốc NCES). */ definition_basis?: string | null }
export interface CipFamily { code: string; title: string; n_programs: number }
export interface OnetOccupation { code: string; title: string; soc_major: string; soc_major_name: string | null; description: string | null; /** Chỉ ở chi tiết 1 mã: mô tả đã bổ sung từ đâu (null = bản gốc O*NET). */ description_basis?: string | null }
export interface SocMajor { code: string; name: string; n_occupations?: number }
export type TaxonomyMatch = 'rule' | 'exact_name' | 'exact_title' | 'alt_title' | 'dataset_map' | 'code' | 'lexical' | 'browse' | 'user_pick'
interface Candidate { match: TaxonomyMatch; match_label: string; score: number; via: string | null; needs_review: boolean }
export type CipCandidate = CipProgram & Candidate
export type OnetCandidate = OnetOccupation & Candidate
export interface CipSearch { query: string; items: CipCandidate[] }
export interface OnetSearch { query: string; items: OnetCandidate[] }

/** Ngành → CIP 2020, mục tiêu → O*NET-SOC 2019 (docs/TAXONOMY.md). */
export interface ProfileTaxonomy {
  available: boolean
  field_cip?: CipProgram | null
  field_input?: string | null
  field_match?: TaxonomyMatch | null
  field_match_label?: string | null
  /** ok = có mã (hiện ô đã chọn); empty = chưa chọn (hiện khung tìm) */
  field_state?: 'ok' | 'empty'
  career_onet?: OnetOccupation | null
  career_soc_major?: SocMajor | null
  career_input?: string | null
  career_match?: TaxonomyMatch | null
  career_match_label?: string | null
  career_state?: 'ok' | 'empty'
  /** Mọi lựa chọn theo thứ tự (phần tử đầu = field_cip / career_onet) – chọn được nhiều ngành / nhiều nghề. */
  fields?: { field: CipProgram; input: string | null; match: TaxonomyMatch | null; match_label: string | null }[]
  careers?: { onet: OnetOccupation; major: SocMajor; input: string | null; match: TaxonomyMatch | null; match_label: string | null }[]
  /** Số lựa chọn tối đa mỗi loại (5) */
  max_choices?: number
}

export interface Profile {
  /** Ngành chính (lựa chọn đầu tiên) */
  field_of_study: string | null
  /** Mọi ngành đã chọn, theo thứ tự */
  fields_of_study: string[]
  interests: string[]
  /** Mục tiêu nghề chính (lựa chọn đầu tiên) */
  career_goal: string | null
  /** Mọi mục tiêu nghề đã chọn, theo thứ tự */
  career_goals: string[]
  taxonomy: ProfileTaxonomy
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
  'missing_fields' | 'updated_at' | 'n_history' | 'onboarding_completed' | 'knowledge' | 'taxonomy' |
  'field_of_study' | 'career_goal' | 'fields_of_study' | 'career_goals'> & {
  onboarding_completed?: boolean
  /** Danh sách đầy đủ theo thứ tự (tối đa 5) – thay cả danh sách đang lưu; [] = xóa hết */
  fields?: ChoiceInput[]
  careers?: ChoiceInput[]
  /** API cũ: một ngành / một nghề (không dùng khi đã gửi fields / careers) */
  field_of_study?: string | null
  career_goal?: string | null
  field_cip_code?: string | null
  field_input?: string | null
  field_match?: TaxonomyMatch | null
  career_onet_code?: string | null
  career_soc_major?: string | null
  career_input?: string | null
  career_match?: TaxonomyMatch | null
}

export interface ChoiceInput { code: string; input?: string | null; match?: TaxonomyMatch | null }

export interface ProfileOptions {
  interests: string[]
  fields_of_study: string[]
  career_goals: string[]
  popular_fields: (CipProgram & { count: number })[]
  popular_careers: { code: string; title: string; soc_major: string; count: number }[]
  levels: string[]
}


/** Trạng thái "đã học" (dùng cho gợi ý) – ứng dụng chỉ có một trạng thái: completed. */
export type CourseStatus = 'completed'
/** Trạng thái lưu trong interactions; not_learned = bản ghi được giữ nhưng xem như chưa học. */
export type InteractionStatus = CourseStatus | 'not_learned'
export type MethodGroup = 'sequence' | 'cf' | 'lexical' | 'semantic'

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
  /** Số người học hiện có (đếm lượt Completed trong interactions); null khi API không tính */
  learners_count?: number | null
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
  /** Nguồn bản ghi lịch sử của người dùng với khóa này: chỉ bản ghi 'web' xóa được. */
  history_source: 'dataset' | 'web' | null
  /** Số người học khóa này hiện có trong dữ liệu (đếm trực tiếp lượt Completed) */
  learners_count: number
  predecessor: CourseCard | null
  series_courses: CourseCard[]
  /** Đề cương theo module (Coursera); rỗng khi nguồn chỉ có đoạn tóm tắt */
  modules: CourseModule[]
  /** Đề cương dạng tóm tắt, không chia module (Udemy, khóa admin nhập văn bản tự do) */
  syllabus_summary: string | null
}

export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number; corrected_q?: string | null }

export interface Facet { value: string; count: number }
/** Lĩnh vực con kèm lĩnh vực cha (Domain → Subdomain) */
export interface SubdomainFacet extends Facet { domain: string | null }
/** Chuyên ngành (chương trình / chứng chỉ) kèm các lĩnh vực của các khóa trong đó */
export interface SpecializationFacet extends Facet { domains: string[] }
export interface Facets {
  domains: Facet[]; subdomains: SubdomainFacet[]; specializations: SpecializationFacet[]
  levels: Facet[]; series: Facet[]; skills: Facet[]
}

/** Thành phần: Markov, BGE-M3 (semantic), BM25 (lexical) – 3 thành phần của công thức λ; NCF – chế độ CF riêng. */
export type ComponentKey = 'markov' | 'ncf' | 'lexical' | 'semantic'
export type RecMode = 'hybrid' | 'markov' | 'lexical' | 'semantic'
/** Công thức λ của lần gợi ý: λ = λmax · n_u / (n_u + μ). */
export interface FormulaInfo { mu: number; beta: number; lambda_max: number; n_u: number; lambda: number }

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
  query_label: string; doc_label: string; shap: number; importance: number; z: number; contribution: number; doc_snippet?: string
  from_course?: string; from_course_key?: string; from_id?: number; aggregation?: string; terms?: string[]; bm25?: number; cosine?: number
  top_percent?: number | null; profile_text?: string; query_snippet?: string
  /** Phần của ô này trong tổng SHAP dương của họ (BM25 hoặc BGE-M3) cho khóa gợi ý. */
  shap_share?: number
}
/** Markov: khóa đã học dẫn tới khóa gợi ý. */
export interface MarkovEvidence {
  from_course: string; from_course_key: string; from_id?: number
  transitions: number; out_transitions: number; probability: number
  /** Hạng của khóa gợi ý trong các khóa được học tiếp sau khóa nguồn, trên tổng n_next khóa. */
  next_rank: number; n_next: number
  recency_weight: number; share: number; n_u: number; lambda: number
}
/** NCF: z-score và khóa đã học gần nhất trong không gian embedding khóa của NeuMF. */
export interface NcfEvidence {
  z: number; models: string[]; cf_mode: string
  from_course?: string; from_course_key?: string; from_id?: number
  embedding_cosine?: number; top_percent?: number | null; co_learners?: number; from_learners?: number
}
export type Evidence = Partial<PairEvidence> & Partial<MarkovEvidence> & Partial<NcfEvidence>
export interface Reason { component: ComponentKey; contribution: number; order?: number; text: string; evidence?: Evidence }

export interface RecSummary {
  /** Thành phần có đóng góp dương lớn nhất; shares = đóng góp dương / tổng đóng góp dương. null khi không có đóng góp dương. */
  driver: ComponentKey | null
  shares: Partial<Record<ComponentKey, number>>
}
export interface RerankDetail {
  /** Hạng theo điểm trong mọi khóa chưa học (trước khi lọc). */
  score_rank: number
  /** Số khóa điểm cao hơn bị loại vì chưa đủ điều kiện, theo lý do. */
  held_back: Partial<Record<'hidden' | 'chain' | 'skills' | 'duplicate', number>>
}
/** Con số quyết định thứ hạng, giảm dần theo #1, #2, …: điểm của chế độ, hoặc số lượt học khi tài khoản trống. */
export interface DisplayValue { kind: 'score' | 'learners'; label: string; value: number; text: string }

export interface RecItem {
  course_id: string
  rank: number
  position_before_rerank: number
  score: number
  match_percentile: number
  n_candidates?: number
  summary?: RecSummary
  rerank_detail?: RerankDetail
  display_value?: DisplayValue
  components: Partial<Record<ComponentKey, ComponentScore>>
  groups: Partial<Record<MethodGroup, number>>
  reasons: Reason[]
  /** Câu giải thích "Why this course" theo tình huống: hồ sơ (ngành / nghề / sở thích), khóa đã học, tiên quyết, chuỗi, phổ biến. */
  why?: WhyLine[]
  skills_to_gain: string[]
  interests_matched: string[]
  missing_prerequisite_skills: string[]
  profile_similarity: number | null
  profile_percentile: number | null
  career_alignment: { cosine: number; percentile: number; level: 'High' | 'Medium' | 'Low' } | null
  context?: { next_in_series: boolean; series: string | null; series_order: number | null; level: string | null; n_history: number }
  level: string | null
  course: CourseCard
}

export type WhyKind = 'score' | 'popularity' | 'field' | 'career' | 'interests' | 'history' | 'prereq' | 'series'
/** ok: chỉ có ở prereq / series – true = đã đáp ứng, false = chưa. */
export interface WhyLine { kind: WhyKind; label: string; text: string; ok?: boolean; evidence?: Record<string, unknown> }

export interface RerankInfo {
  apply_prereq: boolean; prereq_min_coverage: number; n_known_skills: number
  blocked: { hidden: number; chain: number; skills: number; duplicate: number }; complete_scan: boolean
}

export interface NotebookRef { val_ndcg10?: number; test_ndcg10: number; test_hr10?: number; test_mrr?: number }
/** Một chế độ gợi ý: hybrid (công thức λ) hoặc 1 trong 4 mô hình đi kèm. */
export interface Preset {
  key: RecMode
  label: string
  notebook_name?: string
  val_ndcg10: number | null
  test_ndcg10?: number | null
  test_hr10?: number | null
  test_mrr?: number | null
  notebook_reference?: NotebookRef | null
  weights: Partial<Record<ComponentKey, number>> | null
  default: boolean
  components: Record<string, { label: string; group: string }>
  model_version?: string | null
}

/**
 * Một dòng bảng "λ formula · z-score blend" (tab Compare): khóa chưa học theo đúng thứ tự điểm Hybrid, từ vị trí 1 đến
 * khóa cuối của Top-K. `display` = điểm hiện cùng số chữ số thập phân với panel Why (tài khoản trống: số lượt học);
 * `why_score` = đúng câu "Xếp hạng" của panel Why (chỉ khóa được chọn).
 */
export interface RankingRow {
  idx: number; id: number; position: number; course_id: string; title: string; score: number; display: string; learners: number
  z: Partial<Record<ComponentKey, number>>; contribution: Partial<Record<ComponentKey, number>>
  level: string | null; final_rank: number | null
  status: 'selected' | 'filtered' | 'below_cutoff'
  filter_kind: 'hidden' | 'chain' | 'skills' | 'duplicate' | null; filter_reason: string | null
  why_score: string | null
}

export interface RecResponse {
  mode: RecMode
  cf_mode: 'trained' | 'fold_in' | 'none' | 'skipped'
  has_profile: boolean
  formula: FormulaInfo | null
  profile_chunks: string[]
  items: RecItem[]
  n_candidates: number
  n_history: number
  n_filtered_prereq: number
  rerank: RerankInfo
  weights: Partial<Record<ComponentKey, number>>
  active_components: ComponentKey[]
  timings: Record<string, number>
  cold_start: boolean
  has_profile_vector: boolean
  ncf_available: boolean
  preset: Omit<Preset, 'default' | 'components'>
  experiment: { name: string; notebook_name: string; model_version: string | null; val_ndcg10: number | null; test_ndcg10: number | null; test_hr10: number | null; test_mrr: number | null; notebook_reference: NotebookRef | null }
  run_id?: number
}


export interface MyCourse { course: CourseCard; status: InteractionStatus; rating: number | null; date: string; source: 'dataset' | 'web'; updated_at: string }


export interface DemoAccount { user_id: number; email: string; full_name: string; label: string; field_of_study: string; career_goal: string; interests: string; n_history: number }

export interface CompareResponse {
  k: number; model_version: string
  lists: Record<RecMode, { rank: number; score: number; groups: Partial<Record<MethodGroup, number>>; course: CourseCard }[]>
  overlap_with_hybrid: Partial<Record<RecMode, number>>
  ranking: RankingRow[]
  decimals: number | null
  popularity_only: boolean
  formula: FormulaInfo | null
  weights: Partial<Record<ComponentKey, number>>
  /** z đã chuẩn hóa về (-1, 1): z hiển thị = z gốc × scale; z_unit = |z gốc| lớn nhất của người này (ứng với ±max = 0,998) */
  z_norm?: { max: number; z_unit: number; scale: number }
}
