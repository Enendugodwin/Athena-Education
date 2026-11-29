export type Role = "platform_admin" | "school_admin" | "teacher" | "student";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  preferred_language: string;
  is_active: boolean;
  is_verified: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface Membership {
  school_id: string;
  school_name: string;
  role: Role;
  title?: string | null;
  status?: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface LoginResponse {
  user: User;
  tokens: TokenPair;
  memberships: Membership[];
  school_id: string | null;
  role: Role;
}

export interface Me {
  user: User;
  memberships: Membership[];
  active_school_id: string | null;
  role: Role;
  is_platform_admin: boolean;
  student_id: string | null;
  accessibility_profile_id: string | null;
}

export interface School {
  id: string;
  name: string;
  slug: string;
  country: string;
  region: string | null;
  timezone: string;
  default_language: string;
  is_active: boolean;
  members?: number;
  lessons?: number;
}

export interface Block {
  id?: string;
  block_key: string;
  ordinal: number;
  block_type: string;
  heading: string | null;
  body: string;
  structured?: Record<string, unknown>;
  accessibility?: Record<string, unknown>;
  word_count?: number;
}

export interface LessonVersion {
  id: string;
  lesson_id: string;
  version: number;
  title: string;
  summary: string | null;
  objectives: string[];
  duration_minutes: number;
  difficulty: string;
  status: string;
  approved_at: string | null;
  created_at: string;
  blocks?: Block[];
}

export interface LessonSummary {
  id: string;
  title: string;
  subject: string;
  topic: string;
  grade_level: string;
  curriculum: string | null;
  source_language: string;
  status: string;
  origin: string;
  version: number | null;
  current_version_id: string | null;
  translation_count: number;
  tags: string[];
  published_at: string | null;
  created_at: string;
  updated_at: string;
  generation_meta: Record<string, unknown>;
}

export interface Translation {
  id: string;
  lesson_id: string;
  lesson_version_id: string;
  language_code: string;
  status: string;
  title: string;
  objectives: string[];
  summary: string | null;
  blocks: Block[];
  provider: string | null;
  model: string | null;
  completeness: number;
  quality_score: number;
  quality_report: {
    counts?: Record<string, number>;
    issues?: Array<Record<string, unknown>>;
    glossary_terms?: number;
  };
  glossary_applied: number;
  reviewed_by: string | null;
  approved_at: string | null;
  revision: number;
  degraded: boolean;
}

export interface LessonAsset {
  credit?: string | null;
  licence?: string | null;
  source_page?: string | null;
  caption?: string | null;
  id: string;
  lesson_id: string;
  block_key: string | null;
  kind: string;
  language_code: string;
  mime_type: string | null;
  byte_size: number | null;
  duration_seconds: number | null;
  url: string | null;
  transcript: string | null;
  alt_text: string | null;
  provider: string | null;
  verified: boolean;
}

export interface LessonDetail extends LessonSummary {
  versions: LessonVersion[];
  current_version?: LessonVersion;
  translations: Translation[];
  assets: LessonAsset[];
  assessments: Array<{ id: string; title: string; status: string; difficulty: string }>;
}

export interface LessonContent {
  lesson_id: string;
  version_id: string;
  version: number;
  title: string;
  subject: string;
  topic: string;
  grade_level: string;
  source_language: string;
  language: string;
  requested_language: string;
  language_available: boolean;
  fallback_used: boolean;
  objectives: string[];
  summary: string | null;
  duration_minutes: number;
  difficulty: string;
  blocks: Block[];
  assets: LessonAsset[];
  assessments: Array<{
    id: string;
    title: string;
    language_code: string;
    difficulty: string;
    duration_minutes: number;
  }>;
  translation_status: string | null;
  translation_quality: number | null;
}

export interface AssessmentItem {
  id: string;
  ordinal: number;
  item_type: string;
  prompt: string;
  stimulus: string | null;
  options: string[];
  topic_tag: string | null;
  points: number;
  accessibility: Record<string, unknown>;
  correct_answer?: Record<string, unknown>;
  accepted_answers?: string[];
  rubric?: Array<{ description: string; points: number; keywords: string[]; accepted_answers: string[]; match_mode: "any" | "all" }>;
  partial_credit_policy?: "proportional" | "all_or_nothing";
  explanation?: string;
}

export interface Assessment {
  id: string;
  lesson_id: string | null;
  title: string;
  topic: string;
  subject: string;
  language_code: string;
  difficulty: string;
  passing_score: number;
  duration_minutes: number;
  instructions: string | null;
  supports_aac: boolean;
  status: string;
  quality_weight?: number;
  review_notes?: string | null;
  items: AssessmentItem[] | null;
  my_submission?: Submission | null;
  attempt_number?: number;
}

export interface ItemResult {
  item_id: string;
  ordinal: number;
  correct: boolean;
  awarded: number;
  points: number;
  expected: string;
  given: string;
  feedback: string;
  topic_tag: string | null;
}

export interface Submission {
  id: string;
  assessment_id: string;
  student_id: string;
  answers: Record<string, unknown>;
  item_results: ItemResult[];
  score: number | null;
  max_score: number;
  percentage: number | null;
  status: string;
  language_code: string;
  input_mode: string;
  attempt_number: number;
  client_submission_id: string | null;
  offline_created_at: string | null;
  synced_at: string | null;
  graded_at: string | null;
  created_at: string;
  student_name?: string;
}

export interface MasteryRecord {
  id?: string;
  student_id?: string;
  subject: string;
  topic: string;
  mastery_score: number;
  attempts: number;
  correct_streak?: number;
  level: "foundational" | "guided" | "advanced";
  trend: string;
  intervention_flagged: boolean;
  history?: Array<Record<string, unknown>>;
  next_review_at: string | null;
  updated_at?: string;
}

export interface Recommendation {
  kind: "reteach" | "guided_practice" | "extend" | "review_due" | "start";
  topic: string | null;
  subject: string | null;
  priority: "high" | "medium" | "low";
  message: string;
  reason: string;
}

export interface Intervention {
  id: string;
  student_id: string;
  kind: string;
  topic: string;
  rationale: string;
  payload: Record<string, unknown>;
  status: string;
  created_at: string;
  actioned_at: string | null;
  student_name?: string | null;
}

export interface AccessibilityProfile {
  id: string;
  user_id: string;
  student_id: string | null;
  display_name: string;
  is_default: boolean;
  screen_reader_optimized: boolean;
  high_contrast: boolean;
  font_scale: number;
  audio_descriptions: boolean;
  math_accessible: boolean;
  captions_enabled: boolean;
  transcripts_enabled: boolean;
  caption_size: number;
  visual_notifications: boolean;
  sign_language_code: string | null;
  aac_enabled: boolean;
  aac_board_id: string | null;
  text_only_input: boolean;
  tts_output: boolean;
  voice_input_enabled: boolean;
  reduced_motion: boolean;
  keyboard_navigation: boolean;
  simplified_language: boolean;
  extended_time: boolean;
  preferred_pace: "slow" | "standard" | "fast";
  preferred_format: "text" | "audio" | "visual" | "mixed";
  language_code: string;
  extras: Record<string, unknown>;
  updated_at: string;
}

export interface AacSymbol {
  label: string;
  say: string;
  symbol: string;
  category: string;
  color?: string | null;
}

export interface AacBoard {
  id: string;
  name: string;
  language_code: string;
  owner_student_id: string | null;
  is_shared: boolean;
  grid_columns: number;
  symbols: AacSymbol[];
  created_at: string;
}

export interface LanguageSummary {
  code: string;
  name: string;
  native_name: string;
  direction: string;
  is_priority: boolean;
  support_level: string;
}

export interface Capability {
  capability: string;
  declared_level: string;
  declared_provider: string | null;
  reviewer_count: number;
  quality_note: string | null;
  available_now: boolean;
  availability_note: string;
}

export interface LanguageDetail extends LanguageSummary {
  bcp47: string;
  script: string;
  region: string | null;
  capabilities: Capability[];
}

export interface AiJob {
  id: string;
  kind: string;
  status: string;
  provider: string | null;
  model: string | null;
  prompt_key: string | null;
  prompt_version: string | null;
  progress: number;
  attempts: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  latency_ms: number;
  used_fallback: boolean;
  degraded: boolean;
  error_code: string | null;
  error_message: string | null;
  entity_type: string | null;
  entity_id: string | null;
  created_at: string;
  finished_at: string | null;
  result: Record<string, unknown>;
  hint?: string;
}

export interface AiProvider {
  key: string;
  display_name: string;
  configured: boolean;
  privacy_tier: string;
  capabilities: string[];
  enabled: boolean;
  health: string;
  last_checked_at: string | null;
  last_error: string | null;
  latency_ms: number | null;
}

export interface InventoryLine {
  id: string;
  resource_id: string;
  resource_name: string | null;
  category: string | null;
  quantity: number;
  reserved_quantity: number;
  needed_quantity: number;
  available_quantity: number;
  condition: string;
  location: string | null;
  reorder_level: number;
  priority: number;
  notes: string | null;
  school_id: string;
}

export interface ResourceItem {
  id: string;
  name: string;
  category: string;
  subject: string | null;
  grade_level: string | null;
  unit: string;
  unit_weight_kg: number;
  unit_value_usd: number;
  co2e_per_unit_kg: number;
  description: string | null;
}

export interface Transfer {
  id: string;
  resource_id: string;
  resource_name: string | null;
  from_school_id: string;
  from_school_name: string | null;
  to_school_id: string;
  to_school_name: string | null;
  quantity: number;
  status: string;
  priority: number;
  distance_km: number | null;
  match_score: number;
  match_factors: Record<string, number>;
  rationale: string | null;
  transport_mode: string;
  recommended_by: string;
  approved_at: string | null;
  completed_at: string | null;
  verified: boolean;
  rejection_reason: string | null;
  created_at: string;
}

export interface RecommendationMatch {
  resource_id: string;
  resource_name: string;
  requesting_school_id: string;
  from_school_id: string;
  from_school_name: string;
  available: number;
  suggested_quantity: number;
  shortfall: number;
  condition: string;
  priority: number;
  distance_km: number;
  match_score: number;
  match_factors: Record<string, number>;
}

export interface SustainabilitySummary {
  verified: {
    events: number;
    units_reused: number;
    weight_kg: number;
    co2e_kg_avoided: number;
    value_usd: number;
    transfers_completed: number;
  };
  estimated: { transfers_in_flight: number; co2e_kg_projected: number; note: string };
  inventory: {
    units_held: number;
    units_needed: number;
    shortage_lines: number;
    utilisation_rate: number | null;
  };
  as_supplier: { transfers_completed: number; units_redistributed: number; note: string };
}

export interface ClassRoom {
  id: string;
  name: string;
  grade_level: string;
  subject_focus: string | null;
  teacher_id: string | null;
  teacher_name: string | null;
  join_code: string;
  academic_year: string | null;
  capacity: number;
  student_count?: number;
}

export interface StudentRecord {
  id: string;
  user_id: string;
  display_name: string;
  grade_level: string;
  preferred_language: string;
  guardian_email: string | null;
  consent_verified: boolean;
  is_active: boolean;
  email: string | null;
  class_ids: string[];
}

export interface TutorAnswer {
  answer: string;
  follow_up?: string | null;
  confidence: string;
  citations: Array<{
    lesson_id: string;
    lesson_title: string;
    block_key: string | null;
    excerpt: string;
    score: number;
  }>;
  grounded: boolean;
  provider: string | null;
  model?: string;
  degraded: boolean;
  job_id: string | null;
}

export interface OfflineBundle {
  bundle_version: number;
  generated_at: string;
  lesson: LessonContent;
  assessments: Assessment[];
  language: { code: string; direction: string };
  offline: { store_as: string; key: string; note: string };
}
