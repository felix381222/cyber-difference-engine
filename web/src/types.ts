export interface MacroTheme {
  id: string;
  name: string;
  palette: {
    primary: string;
    secondary: string;
    background: string;
    text: string;
  };
  font_family: string;
  base_step_fps: number;
  max_pair_complexity: number;
  asset: string;
}

export interface DirectorModule {
  id: string;
  version: string;
  group: string;
  complexity_cost: number;
  semantic_anchor: string;
  trigger_keywords: string[];
  director_constraints: {
    tension_range: [number, number];
    tempo_range: [number, number];
    shot_scale: string;
    cooldown_beats: number;
    forbidden_prev_groups: string[];
    preferred_next_groups: string[];
  };
  tracks: {
    camera: Record<string, unknown>;
    transition_in: Record<string, unknown>;
    mechanism_hud: Record<string, unknown>;
    telemetry_overlay: Record<string, unknown>;
    post_fx: Record<string, unknown>;
  };
  param_bindings: Record<string, string>;
}

export interface PrefabAsset {
  id: string;
  name: string;
  name_en: string;
  url: string;
  filename: string;
  category: string;
  theme: string;
  primitive: string;
  blend_mode: "screen" | "lighten" | "normal" | string;
  aspect: string;
  bytes?: number;
  prompt: string;
}

export interface PrefabsManifest {
  generated_by: string;
  updated_at: string | null;
  assets: PrefabAsset[];
}

export interface CatalogResponse {
  model: {
    name: string;
    artifact: string;
    int8_size_mb: number;
    embedding_dim: number;
    module_count: number;
    primitive_count: number;
    theme_count: number;
  };
  themes: MacroTheme[];
  groups: string[];
  transition_matrix: {
    groups: string[];
    probabilities: Record<string, Record<string, number>>;
    forbidden: [string, string][];
  };
  primitives: Array<{
    id: string;
    track: string;
    operator: string;
    parameters: Record<string, unknown>;
  }>;
  modules: DirectorModule[];
  prefabs: PrefabsManifest;
}

export interface TimelineBeat {
  index: number;
  start_s: number;
  duration_s: number;
  end_s: number;
  text: string;
  target_curve_tension: number;
  director: {
    tension: number;
    tempo: number;
    shot_scale: "EXTREME_CLOSE_UP" | "CLOSE_UP" | "MEDIUM" | "WIDE";
    shot_scale_conf: number;
    mood: "COOL" | "NEUTRAL" | "WARM";
    mood_conf: number;
  };
  lexicon_hits: Array<{
    term: string;
    kind: string;
    weight: number;
    modules: string[];
  }>;
  module: {
    id: string;
    group: string;
    complexity_cost: number;
    semantic_anchor: string;
    tracks: DirectorModule["tracks"];
  };
  param_bindings: Record<string, number | string>;
  utility_score: number;
  score_breakdown: {
    sim: number;
    p_trans: number;
    curve_match: number;
    director_match: number;
    lexicon: number;
    fatigue: number;
  };
  top3_candidates: Array<{
    module_id: string;
    group: string;
    score: number;
    sim: number;
  }>;
}

export interface DirectResponse {
  theme: MacroTheme;
  curve_preset: string;
  total_duration_s: number;
  beat_count: number;
  inference_ms: number;
  per_beat_ms: number;
  telemetry: {
    illegal_transitions: number;
    budget_violations: number;
    max_pair_complexity: number;
    unique_modules: number;
    recent3_repeat_rate: number;
    curve_fit_mae: number;
  };
  timeline: TimelineBeat[];
}

export interface SampleScript {
  id: string;
  title: string;
  style: string;
  theme_id: string;
  text: string;
}

export type { SceneV1 } from "./scene/core";
