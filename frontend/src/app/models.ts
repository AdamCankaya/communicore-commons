export type Status = "idle" | "thinking" | "tool" | "done" | "error" | "stale";

export function statusLabel(status: string): string {
  if (status === "stale") return "Idle";
  return status === "tool" ? "Using Tool" : status;
}
export type AnimationOverrides = Partial<Record<Exclude<Status, "stale">, string>>;

export interface Persona {
  animation?: { preset: string; overrides?: AnimationOverrides };
  theme?: string;
  custom?: boolean;
  id: string;
  name: string;
  avatar: string;
  avatar_version?: string;
  avatar_sprite?: string;
  avatar_url?: string;
  personality: string;
  background: string;
  role_tags: string[];
  guide_role?: string;
  guide_source?: string;
}
export interface ProjectGuide {
  filename: string;
  entries_found?: number;
  matched_count?: number;
  unmatched_names?: string[];
  matched_teams?: string[];
  sources?: string[];
  error?: string;
}
export interface Live {
  ambiguous?: boolean;
  review_assignment?: boolean;
  is_subagent?: boolean;
  parent_thread_id?: string;
  started_ts?: string;
  tool_counts?: Record<string, number>;
  error_count?: number;
  thread_title?: string | null;
  ide_open?: boolean | null;
  read_only?: boolean | null;
  sandbox_mode?: string | null;
  approval_policy?: string | null;
  network_access?: boolean | null;
  model?: string;
  session_source?: string;
  agent_id: string;
  runtime_id: string;
  workspace: string;
  status: Status;
  current_task: string;
  detail?: string;
  agent_nickname?: string;
  agent_role?: string;
  prompt_profile?: { roles?: string[]; specialties?: string[]; characteristics?: string[] };
  tool?: string;
  turn_count: number;
  ts: string;
  history?: Array<{
    ts: string;
    status?: string;
    summary?: string;
    current_task?: string;
    detail?: string;
    tool?: string;
  }>;
}
export interface Project {
  teams?: string[];
  id: string;
  label: string;
  roster: string;
  active: number;
  available: boolean;
  inherits: boolean;
  personas: Persona[];
  guide?: ProjectGuide;
}
export interface Team {
  id: string;
  name: string;
  builtin: boolean;
  members: { id: string; aliases: string[] }[];
}
export interface LibraryPayload {
  characters: Persona[];
  teams: Team[];
}
export interface WorkspacesPayload {
  library?: LibraryPayload;
  projects: Project[];
  choices: string[];
  default_roster: string;
  replay: boolean;
}
