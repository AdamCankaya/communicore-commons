export type Status = "idle" | "thinking" | "tool" | "done" | "error" | "stale";
export interface Persona {
  id: string;
  name: string;
  avatar: string;
  avatar_version?: string;
  avatar_sprite?: string;
  avatar_url?: string;
  personality: string;
  background: string;
  role_tags: string[];
}
export interface Live {
  is_subagent?: boolean;
  thread_title?: string | null;
  ide_open?: boolean | null;
  read_only?: boolean | null;
  agent_id: string;
  runtime_id: string;
  workspace: string;
  status: Status;
  current_task: string;
  detail?: string;
  agent_nickname?: string;
  agent_role?: string;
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
  id: string;
  label: string;
  roster: string;
  active: number;
  available: boolean;
  inherits: boolean;
  personas: Persona[];
}
export interface WorkspacesPayload {
  projects: Project[];
  choices: string[];
  default_roster: string;
  replay: boolean;
}
