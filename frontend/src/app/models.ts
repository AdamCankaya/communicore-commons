export type Status = "idle" | "thinking" | "tool" | "done" | "error" | "stale";
export interface Persona {
  id: string;
  name: string;
  avatar: string;
  avatar_version?: string;
  personality: string;
  background: string;
  role_tags: string[];
  read_only?: boolean;
}
export interface Live {
  agent_id: string;
  runtime_id: string;
  workspace: string;
  status: Status;
  current_task: string;
  detail?: string;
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
