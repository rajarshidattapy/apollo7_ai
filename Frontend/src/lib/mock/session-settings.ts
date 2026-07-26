/** Session-persisted studio preferences (local only). */

export type SettingsSection =
  | "account"
  | "providers"
  | "notifications"
  | "workspace"
  | "exports"
  | "services";

export interface StudioSettings {
  /** Preferred image / lock model label shown in Director framing */
  imageModel: string;
  /** Preferred language model for Director reasoning */
  directorModel: string;
  notifyProductionComplete: boolean;
  notifyExportComplete: boolean;
  notifySceneApproved: boolean;
  notifyRegenerationFailed: boolean;
  notifyReviewReady: boolean;
  /** Workspace density: editor chrome scale */
  timelineDensity: "compact" | "standard" | "wide";
  showDirectorStream: boolean;
  showAgentPulse: boolean;
  defaultExportFormat: "Movie" | "Trailer" | "Reel" | "Podcast";
  defaultAspect: "16:9" | "9:16" | "1:1";
  databricksCharacterApp: boolean;
  clerkAccountLinked: boolean;
}

export const DEFAULT_SETTINGS: StudioSettings = {
  imageModel: "gpt-image-2-2026-04-21",
  directorModel: "Director default",
  notifyProductionComplete: true,
  notifyExportComplete: true,
  notifySceneApproved: true,
  notifyRegenerationFailed: true,
  notifyReviewReady: true,
  timelineDensity: "standard",
  showDirectorStream: true,
  showAgentPulse: true,
  defaultExportFormat: "Movie",
  defaultAspect: "16:9",
  databricksCharacterApp: true,
  clerkAccountLinked: true,
};

const STORAGE_KEY = "orpheus.studioSettings";
export const SETTINGS_EVENT = "orpheus:settings";

export const SETTINGS_SECTIONS: {
  id: SettingsSection;
  label: string;
  index: string;
  blurb: string;
}[] = [
  {
    id: "account",
    label: "Account",
    index: "01",
    blurb: "Identity on the slate — who signs the production.",
  },
  {
    id: "providers",
    label: "AI Providers",
    index: "02",
    blurb: "Which models the Director may call.",
  },
  {
    id: "notifications",
    label: "Notifications",
    index: "03",
    blurb: "Which production events interrupt the booth.",
  },
  {
    id: "workspace",
    label: "Workspace",
    index: "04",
    blurb: "Editor chrome and Director stream defaults.",
  },
  {
    id: "exports",
    label: "Export Preferences",
    index: "05",
    blurb: "Default deliverable format and frame.",
  },
  {
    id: "services",
    label: "Connected Services",
    index: "06",
    blurb: "Integrations the studio trusts.",
  },
];

function emit(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(SETTINGS_EVENT));
}

export function loadSettings(): StudioSettings {
  if (typeof window === "undefined") return { ...DEFAULT_SETTINGS };
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    return { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<StudioSettings>) };
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(next: StudioSettings): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  emit();
}

export function patchSettings(
  patch: Partial<StudioSettings>,
): StudioSettings {
  const next = { ...loadSettings(), ...patch };
  saveSettings(next);
  return next;
}

export function resetSettings(): StudioSettings {
  saveSettings({ ...DEFAULT_SETTINGS });
  return { ...DEFAULT_SETTINGS };
}
