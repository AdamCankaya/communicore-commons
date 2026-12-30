import { Injectable, signal } from "@angular/core";

export type DensityMode = "comfortable" | "compact";

const STORAGE_KEY = "communicore-dashboard-prefs-v1";

interface SavedPrefs {
  density: DensityMode;
  desktopAlerts: boolean;
  soundAlerts: boolean;
}

@Injectable({ providedIn: "root" })
export class DashboardPrefs {
  readonly density = signal<DensityMode>("comfortable");
  readonly desktopAlerts = signal(false);
  readonly soundAlerts = signal(false);

  constructor() {
    this.load();
  }

  private load(): void {
    try {
      const raw = typeof localStorage !== "undefined" ? localStorage.getItem(STORAGE_KEY) : null;
      if (!raw) return;
      const parsed = JSON.parse(raw) as Partial<SavedPrefs>;
      if (parsed.density === "compact" || parsed.density === "comfortable") {
        this.density.set(parsed.density);
      }
      if (typeof parsed.desktopAlerts === "boolean") this.desktopAlerts.set(parsed.desktopAlerts);
      if (typeof parsed.soundAlerts === "boolean") this.soundAlerts.set(parsed.soundAlerts);
    } catch {
      /* Ignore unavailable or invalid storage. */
    }
  }

  private persist(): void {
    try {
      if (typeof localStorage === "undefined") return;
      const value: SavedPrefs = {
        density: this.density(),
        desktopAlerts: this.desktopAlerts(),
        soundAlerts: this.soundAlerts(),
      };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
    } catch {
      /* Ignore unavailable storage. */
    }
  }

  setDensity(mode: DensityMode): void {
    this.density.set(mode);
    this.persist();
  }

  setSoundAlerts(enabled: boolean): void {
    this.soundAlerts.set(enabled);
    this.persist();
  }

  setDesktopAlerts(enabled: boolean): void {
    if (!enabled) {
      this.desktopAlerts.set(false);
      this.persist();
      return;
    }
    if (typeof Notification === "undefined") {
      this.desktopAlerts.set(false);
      this.persist();
      return;
    }
    if (Notification.permission === "granted") {
      this.desktopAlerts.set(true);
      this.persist();
      return;
    }
    if (Notification.permission !== "denied") {
      Notification.requestPermission().then(result => {
        this.desktopAlerts.set(result === "granted");
        this.persist();
      }).catch(() => {
        this.desktopAlerts.set(false);
        this.persist();
      });
    }
  }

  notify(agentName: string, status: string, task: string, elapsedSec: number): void {
    const isError = status === "error";
    const isDone = status === "done" && elapsedSec >= 10;
    if (!isError && !isDone) return;

    if (this.desktopAlerts() && typeof Notification !== "undefined" && Notification.permission === "granted") {
      try {
        new Notification(`${agentName}: ${isError ? "Error" : "Done"}`, {
          body: task || (isError ? "Turn failed or interrupted." : "Turn completed."),
        });
      } catch {
        /* Ignore browser notification errors. */
      }
    }

    if (this.soundAlerts() && typeof AudioContext !== "undefined") {
      try {
        const ctx = new AudioContext();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = isError ? "sawtooth" : "sine";
        osc.frequency.value = isError ? 240 : 520;
        gain.gain.value = 0.04;
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + (isError ? 0.18 : 0.12));
        osc.onended = () => { ctx.close().catch(() => {}); };
      } catch {
        /* Ignore audio errors when autoplay is blocked. */
      }
    }
  }
}

export function updateTabBadge(activeCount: number, errorCount: number, connected: boolean): void {
  if (typeof document === "undefined") return;
  const baseTitle = "CommuniCore Commons";
  if (!connected) {
    document.title = `(offline) ${baseTitle}`;
  } else if (activeCount > 0 || errorCount > 0) {
    const parts: string[] = [];
    if (activeCount > 0) parts.push(`${activeCount} active`);
    if (errorCount > 0) parts.push(`${errorCount} err`);
    document.title = `(${parts.join(" · ")}) ${baseTitle}`;
  } else {
    document.title = baseTitle;
  }

  let link = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
  if (!link) {
    link = document.createElement("link");
    link.rel = "icon";
    document.head?.appendChild(link);
  }
  const dotColor = errorCount > 0 ? "#ff6b6b" : activeCount > 0 ? "#f0c86b" : "";
  const dot = dotColor ? `<circle cx="24" cy="8" r="6" fill="${dotColor}" stroke="#102348" stroke-width="2"/>` : "";
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#182d53"/><circle cx="16" cy="16" r="7" fill="#88dfd6"/>${dot}</svg>`;
  link.href = `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
