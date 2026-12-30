import { Injectable, computed, signal } from "@angular/core";
import { HttpClient } from "@angular/common/http";
import { Observable, Subject, timer } from "rxjs";
import { Live, Persona, WorkspacesPayload } from "./models";

@Injectable({ providedIn: "root" })
export class RosterConfigService {
  constructor(private http: HttpClient) {}
  roster(): Observable<Persona[]> {
    return this.http.get<Persona[]>("/api/roster");
  }
  config(): Observable<{
    stale_timeout: number;
    history_cap: number;
    replay: boolean;
    adapters?: string[];
  }> {
    return this.http.get<{
      stale_timeout: number;
      history_cap: number;
      replay: boolean;
      adapters?: string[];
    }>("/api/config");
  }
  settings(): Observable<{
    stale_timeout: number;
    history_cap: number;
    redact_paths: boolean;
    redact_env: boolean;
    host: string;
    port: number;
    adapters: string[];
    demo: boolean;
  }> {
    return this.http.get<{
      stale_timeout: number;
      history_cap: number;
      redact_paths: boolean;
      redact_env: boolean;
      host: string;
      port: number;
      adapters: string[];
      demo: boolean;
    }>("/api/settings");
  }
  saveSettings(data: {
    stale_timeout: number;
    history_cap: number;
    redact_paths: boolean;
    redact_env: boolean;
  }): Observable<{
    stale_timeout: number;
    history_cap: number;
    redact_paths: boolean;
    redact_env: boolean;
    host: string;
    port: number;
    adapters: string[];
    demo: boolean;
  }> {
    return this.http.put<{
      stale_timeout: number;
      history_cap: number;
      redact_paths: boolean;
      redact_env: boolean;
      host: string;
      port: number;
      adapters: string[];
      demo: boolean;
    }>("/api/settings", data, { headers: { "X-CommuniCore": "1" } });
  }
  diagnostics(): Observable<{ warnings: string[] }> {
    return this.http.get<{ warnings: string[] }>("/api/diagnostics");
  }
  agents(): Observable<Live[]> {
    return this.http.get<Live[]>("/api/agents");
  }
  workspaces(): Observable<WorkspacesPayload> {
    return this.http.get<WorkspacesPayload>("/api/workspaces");
  }
  browseWorkspace(): Observable<{ path: string | null }> {
    return this.http.post<{ path: string | null }>("/api/workspaces/browse", {}, {
      headers: { "X-CommuniCore": "1" },
    });
  }
  addWorkspace(path: string, team: string): Observable<WorkspacesPayload> {
    return this.http.post<WorkspacesPayload>("/api/workspaces", { path, teams: team ? [team] : [] }, {
      headers: { "X-CommuniCore": "1" },
    });
  }
  saveLibrary(data: Record<string, unknown>): Observable<WorkspacesPayload> {
    return this.http.post<WorkspacesPayload>("/api/library", data, {
      headers: { "X-CommuniCore": "1" },
    });
  }
  exportLibraryPack(): Observable<Record<string, unknown>> {
    return this.http.get<Record<string, unknown>>("/api/library/export");
  }
  importLibraryPack(
    pack: Record<string, unknown>,
    dryRun: boolean,
    conflict: "skip" | "duplicate" | "overwrite",
  ): Observable<{ summary: Record<string, unknown>; overview: WorkspacesPayload }> {
    return this.http.post<{ summary: Record<string, unknown>; overview: WorkspacesPayload }>(
      "/api/library/import",
      { pack, dry_run: dryRun, conflict },
      { headers: { "X-CommuniCore": "1" } },
    );
  }
  removeWorkspace(id: string): Observable<WorkspacesPayload> {
    return this.http.delete<WorkspacesPayload>(`/api/workspaces/${encodeURIComponent(id)}`, {
      headers: { "X-CommuniCore": "1" },
    });
  }
  rebind(agent: Live, id: string): Observable<Live> {
    return this.http.post<Live>(
      `/api/bindings/${encodeURIComponent(agent.runtime_id)}`,
      { workspace: agent.workspace, ...(id ? {agent_id: id} : {automatic: true}) },
      { headers: { "X-CommuniCore": "1" } },
    );
  }
}

@Injectable({ providedIn: "root" })
export class AgentStoreService {
  readonly personas = signal<Persona[]>([]);
  readonly live = signal<Record<string, Live>>({});
  readonly selected = signal<string | null>(null);
  readonly historyCap = signal(100);
  readonly selectedAgent = computed(() => {
    const id = this.selected();
    return id ? (this.personas().find((p) => p.id === id) ?? null) : null;
  });
  readonly agents = computed<Array<{ persona: Persona; live?: Live }>>(() => {
    const personas = this.personas(),
      live = Object.values(this.live()),
      known = new Set(personas.map((p) => p.id));
    return [
      ...personas.flatMap((p) => {
        const bound = live.filter((a) => a.agent_id === p.id);
        return bound.length
          ? bound.map((a) => ({ persona: p, live: a }))
          : [{ persona: p }];
      }),
      ...live
        .filter((a) => !known.has(a.agent_id))
        .map((a) => ({
          persona: {
            id: a.agent_id,
            name: `Worker ${a.agent_id}`,
            avatar: `/media/${encodeURIComponent(a.agent_id)}`,
            personality: "Unmapped runtime worker",
            background: "This worker has no roster assignment yet.",
            role_tags: [],
          } as Persona,
          live: a,
        })),
    ];
  });
  readonly activeAgents = computed(() =>
    this.agents().filter(
      (a) => a.live && ["thinking", "tool"].includes(a.live.status),
    ),
  );
  readonly readOnlyAgents = computed(() =>
    this.agents().filter((a) => a.live?.read_only === true),
  );
  readonly byStatus = computed(() => {
    const result: Record<string, ReturnType<AgentStoreService["agents"]>> = {};
    for (const item of this.agents()) {
      const key = item.live?.status ?? "idle";
      result[key] = [...(result[key] ?? []), item];
    }
    return result;
  });
  setRoster(items: Persona[]): void {
    this.personas.set([...items]);
  }
  replaceLive(items: Live[]): void {
    this.live.set(
      Object.fromEntries(
        items.map((item) => [
          `${item.workspace}:${item.runtime_id}`,
          { ...item, read_only: item.read_only ?? null },
        ]),
      ),
    );
  }
  merge(item: Live): void {
    this.live.update((current) => {
      const key = `${item.workspace}:${item.runtime_id}`,
        old = current[key];
      let history = item.history ?? old?.history ?? [];
      if (
        !item.history &&
        (!old || item.ts !== old.ts || item.status !== old.status ||
          item.current_task !== old.current_task || item.tool !== old.tool)
      ) {
        history = [
          ...history,
          {
            ts: item.ts,
            status: item.status,
            detail: item.detail,
            tool: item.tool,
            summary: item.current_task || item.status,
          },
        ].slice(-this.historyCap());
      }
      return {
        ...current,
        [key]: {
          ...old,
          ...item,
          tool: item.tool,
          read_only: item.read_only ?? null,
          sandbox_mode: item.sandbox_mode ?? null,
          approval_policy: item.approval_policy ?? null,
          network_access: item.network_access ?? null,
          history,
        },
      };
    });
  }
  mergeMany(items: Live[]): void {
    items.forEach((item) => this.merge(item));
  }
  select(id: string | null): void {
    this.selected.set(id);
  }
  setHistoryCap(cap: number): void {
    this.historyCap.set(Math.max(1, cap));
  }
}

@Injectable({ providedIn: "root" })
export class AgentStreamService {
  readonly connected = signal(false);
  private source?: EventSource;
  private stopped = false;
  private retry = 1000;
  private recovering = false;
  private messages = new Subject<Live>();
  private snapshots = new Subject<Live[]>();
  private rosterUpdates = new Subject<Persona[]>();
  private workspaceUpdates = new Subject<WorkspacesPayload>();
  readonly events = this.messages.asObservable();
  readonly snapshotEvents = this.snapshots.asObservable();
  readonly rosterEvents = this.rosterUpdates.asObservable();
  readonly workspaceEvents = this.workspaceUpdates.asObservable();
  connect(): void {
    this.stopped = false;
    this.open();
  }
  private open(): void {
    if (this.stopped) return;
    if (typeof EventSource === "undefined") {
      this.connected.set(false);
      return;
    }
    this.source?.close();
    const source = new EventSource("/api/events");
    this.source = source;
    source.onopen = () => {
      if (this.recovering) {
        window.location.reload();
        return;
      }
      this.connected.set(true);
      this.retry = 1000;
    };
    source.onerror = () => {
      if (this.connected()) this.recovering = true;
      this.connected.set(false);
      source.close();
      if (!this.stopped) {
        const delay = this.retry;
        this.retry = Math.min(this.retry * 2, 30000);
        timer(delay).subscribe(() => this.open());
      }
    };
    source.onmessage = (event) => this.parse(event.data);
    source.addEventListener("snapshot", (event) => {
      try {
        this.snapshots.next(JSON.parse((event as MessageEvent).data) as Live[]);
      } catch {
        /* Ignore malformed snapshots. */
      }
    });
    source.addEventListener("roster", (event) => {
      try {
        this.rosterUpdates.next(
          JSON.parse((event as MessageEvent).data) as Persona[],
        );
      } catch {
        /* Ignore malformed rosters. */
      }
    });
    source.addEventListener("workspaces", (event) => {
      try {
        this.workspaceUpdates.next(JSON.parse((event as MessageEvent).data) as WorkspacesPayload);
      } catch { /* Ignore malformed workspace frames. */ }
    });
  }
  private parse(raw: string): void {
    try {
      const value = JSON.parse(raw) as Live | Live[];
      (Array.isArray(value) ? value : [value]).forEach((item) =>
        this.messages.next(item),
      );
    } catch {
      /* Ignore malformed server frames and keep the stream alive. */
    }
  }
  close(): void {
    this.stopped = true;
    this.source?.close();
    this.connected.set(false);
  }
}
