export type Stage =
  | "excavation"
  | "foundation"
  | "structural_frame"
  | "masonry"
  | "roofing"
  | "finishing"
  | "unclear";

export type FindingType =
  | "no_helmet"
  | "no_vest"
  | "no_boots"
  | "no_gloves"
  | "no_goggle"
  | "fall_edge"
  | "excavation"
  | "vehicle_proximity";

export interface Project {
  id: number;
  name: string;
  location: string;
  created_at: string;
}

export interface Zone {
  id: number;
  project_id: number;
  name: string;
}

export interface Finding {
  id: number;
  photo_id: number;
  type: FindingType;
  source: "detector" | "ai_suggestion" | "manual";
  confidence: number;
  box: number[] | null;
  evidence: string | null;
  status: "unverified" | "confirmed" | "rejected";
  person_index: number | null;
  note: string | null;
}

export interface Photo {
  id: number;
  zone_id: number;
  taken_at: string;
  stage_suggested: Stage | null;
  stage_confirmed: Stage | null;
  analysis_status: "uploaded" | "pending" | "running" | "done" | "failed";
  analysis_error: string | null;
  file_url: string;
  findings: Finding[];
}

export interface Priority {
  zone_id: number;
  zone_name: string;
  priority: "HIGH" | "MEDIUM" | "LOW" | "NOT ASSESSED";
  score: number | null;
  reasons: Finding[];
  photo_id: number | null;
  stale: boolean;
}

export interface ChangeResult {
  id: number;
  status: "ok" | "viewpoint_mismatch";
  message: string | null;
  changed_fraction: number | null;
  regions: number[][];
}
