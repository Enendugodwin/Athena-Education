export interface EducationIndicator {
  indicator_code: string;
  indicator_name: string;
  description: string | null;
  category: string;
  unit: string;
  measurement_type: string;
  sex_disaggregation: string;
  observations: number;
  first_year: number | null;
  last_year: number | null;
}

export interface EducationCountry {
  country_code: string;
  country_name: string;
  is_country: boolean;
  code_was_missing: boolean;
}

export interface EducationOverview {
  datasets: number;
  observations: number;
  entities: number;
  countries: number;
  indicators: number;
  year_range: [number | null, number | null];
  last_import: string | null;
  indicators_detail: Array<{
    indicator_code: string;
    name: string;
    unit: string;
    latest_year: number | null;
    observations: number;
  }>;
}

export interface TrendPoint {
  year: number;
  value: number;
  observation_id: string;
  quality: string;
}

export interface TrendSeries {
  country_code: string;
  country_name: string;
  points: TrendPoint[];
  latest: TrendPoint | null;
  change: number | null;
  years_observed: number;
}

export interface TrendPayload {
  indicator: {
    indicator_code: string;
    indicator_name: string;
    unit: string;
    measurement_type: string;
    category: string;
    description: string | null;
  } | null;
  series: TrendSeries[];
  note?: string;
}

export interface GenderGapPoint {
  year: number;
  female: number;
  male: number;
  gap: number;
  favours: "female" | "male" | "equal";
  observation_ids: string[];
}

export interface GenderGapPayload {
  country?: { country_code: string; country_name: string };
  level?: string;
  label?: string;
  unit?: string | null;
  measurement_type?: string | null;
  definition?: string;
  caveat?: string;
  points?: GenderGapPoint[];
  latest?: GenderGapPoint | null;
  error?: string;
}


export interface EducationDataset {
  dataset_name: string;
  original_filename: string;
  checksum: string;
  record_count: number;
  accepted_count: number;
  rejected_count: number;
  missing_value_count: number;
  duplicate_count: number;
  import_status: "pending" | "succeeded" | "partial" | "failed";
  imported_at: string | null;
  licence: string | null;
  quality_report: {
    missing_codes?: number;
    unresolved_entities?: string[];
    invalid_values?: string[];
    columns?: string[];
    missing_columns?: string[];
  };
}
