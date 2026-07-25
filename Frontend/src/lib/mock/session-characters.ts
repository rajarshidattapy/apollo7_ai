/** Session-scoped character cast lock shelf (mock). */

export type PlateAngle =
  | "front"
  | "three_quarter_l"
  | "three_quarter_r"
  | "profile_l"
  | "profile_r"
  | "expression"
  | "mapper";

export type PlateSource = "upload" | "camera" | null;

export interface CharacterPlate {
  angle: PlateAngle;
  required: boolean;
  dataUrl: string | null;
  source: PlateSource;
}

export type CharacterStatus = "draft" | "locking" | "locked";

export interface MockCharacter {
  id: string;
  name: string;
  role: string;
  notes: string;
  status: CharacterStatus;
  plates: CharacterPlate[];
  lockStrength: number;
  createdAt: string;
  projectId: string | null;
}

export interface CharacterShelf {
  characters: MockCharacter[];
}

const STORAGE_KEY = "orpheus.mockCharacters";
const EVENT = "orpheus:characters";

export const PLATE_META: {
  angle: PlateAngle;
  label: string;
  required: boolean;
  prompt: string;
}[] = [
  {
    angle: "front",
    label: "Front",
    required: true,
    prompt: "Face the lens. Neutral expression. Eyes to camera.",
  },
  {
    angle: "three_quarter_l",
    label: "¾ Left",
    required: true,
    prompt: "Turn slightly left — keep both eyes visible.",
  },
  {
    angle: "three_quarter_r",
    label: "¾ Right",
    required: true,
    prompt: "Turn slightly right — keep both eyes visible.",
  },
  {
    angle: "profile_l",
    label: "Profile L",
    required: true,
    prompt: "Full left profile. Chin level.",
  },
  {
    angle: "profile_r",
    label: "Profile R",
    required: true,
    prompt: "Full right profile. Chin level.",
  },
  {
    angle: "expression",
    label: "Expression",
    required: false,
    prompt: "One emotional beat — smile, tension, or resolve.",
  },
  {
    angle: "mapper",
    label: "Mapper",
    required: false,
    prompt: "Optional turnaround / costume plate for continuity.",
  },
];

function emit() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(EVENT));
}

function emptyPlates(): CharacterPlate[] {
  return PLATE_META.map((m) => ({
    angle: m.angle,
    required: m.required,
    dataUrl: null,
    source: null,
  }));
}

export function computeLockStrength(plates: CharacterPlate[]): number {
  const required = plates.filter((p) => p.required);
  if (!required.length) return 0;
  const filled = required.filter((p) => Boolean(p.dataUrl)).length;
  return Math.round((filled / required.length) * 100);
}

export function requiredPlatesComplete(plates: CharacterPlate[]): boolean {
  return plates.filter((p) => p.required).every((p) => Boolean(p.dataUrl));
}

export function portraitFrom(character: MockCharacter): string | null {
  return (
    character.plates.find((p) => p.angle === "front" && p.dataUrl)?.dataUrl ??
    character.plates.find((p) => p.dataUrl)?.dataUrl ??
    null
  );
}

function readShelf(): CharacterShelf {
  if (typeof window === "undefined") return { characters: [] };
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return { characters: [] };
    return JSON.parse(raw) as CharacterShelf;
  } catch {
    return { characters: [] };
  }
}

function writeShelf(shelf: CharacterShelf) {
  if (typeof window === "undefined") return;
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(shelf));
  emit();
}

export function loadCharacters(): MockCharacter[] {
  return readShelf().characters;
}

export function loadCharacter(id: string): MockCharacter | null {
  return readShelf().characters.find((c) => c.id === id) ?? null;
}

export function saveCharacter(character: MockCharacter): void {
  const shelf = readShelf();
  const idx = shelf.characters.findIndex((c) => c.id === character.id);
  const characters =
    idx >= 0
      ? shelf.characters.map((c) => (c.id === character.id ? character : c))
      : [character, ...shelf.characters];
  writeShelf({ characters });
}

export function deleteCharacter(id: string): void {
  const shelf = readShelf();
  writeShelf({
    characters: shelf.characters.filter((c) => c.id !== id),
  });
}

export function clearAllCharacters(): void {
  writeShelf({ characters: [] });
}

export function createDraftCharacter(
  projectId: string | null = null,
): MockCharacter {
  const plates = emptyPlates();
  return {
    id: `char-${Date.now()}`,
    name: "",
    role: "",
    notes: "",
    status: "draft",
    plates,
    lockStrength: 0,
    createdAt: new Date().toISOString(),
    projectId,
  };
}

export function withPlate(
  character: MockCharacter,
  angle: PlateAngle,
  dataUrl: string,
  source: Exclude<PlateSource, null>,
): MockCharacter {
  const plates = character.plates.map((p) =>
    p.angle === angle ? { ...p, dataUrl, source } : p,
  );
  return {
    ...character,
    status: "locking",
    plates,
    lockStrength: computeLockStrength(plates),
  };
}

export function clearPlate(
  character: MockCharacter,
  angle: PlateAngle,
): MockCharacter {
  const plates = character.plates.map((p) =>
    p.angle === angle ? { ...p, dataUrl: null, source: null } : p,
  );
  return {
    ...character,
    plates,
    lockStrength: computeLockStrength(plates),
  };
}

export function confirmLock(character: MockCharacter): MockCharacter | null {
  if (!requiredPlatesComplete(character.plates)) return null;
  if (!character.name.trim()) return null;
  return {
    ...character,
    name: character.name.trim(),
    role: character.role.trim(),
    status: "locked",
    lockStrength: 100,
  };
}

export function plateLabel(angle: PlateAngle): string {
  return PLATE_META.find((m) => m.angle === angle)?.label ?? angle;
}

export function platePrompt(angle: PlateAngle): string {
  return (
    PLATE_META.find((m) => m.angle === angle)?.prompt ??
    "Hold position for the Director."
  );
}

export const CHARACTERS_EVENT = EVENT;

/**
 * Resize + JPEG-compress an image File or data URL for sessionStorage.
 * Caps longest edge at `maxEdge` px.
 */
export async function compressImageToDataUrl(
  input: File | string,
  maxEdge = 720,
  quality = 0.7,
): Promise<string> {
  const src =
    typeof input === "string" ? input : await fileToDataUrl(input);

  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxEdge / Math.max(img.width, img.height));
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("Canvas unavailable"));
        return;
      }
      ctx.drawImage(img, 0, 0, w, h);
      resolve(canvas.toDataURL("image/jpeg", quality));
    };
    img.onerror = () => reject(new Error("Image decode failed"));
    img.src = src;
  });
}

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("File read failed"));
    reader.readAsDataURL(file);
  });
}

/** Capture current video frame as compressed JPEG data URL. */
export async function captureVideoFrame(
  video: HTMLVideoElement,
  maxEdge = 720,
  quality = 0.7,
): Promise<string> {
  const canvas = document.createElement("canvas");
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const scale = Math.min(1, maxEdge / Math.max(vw, vh));
  canvas.width = Math.max(1, Math.round(vw * scale));
  canvas.height = Math.max(1, Math.round(vh * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas unavailable");
  // Mirror selfie preview to match what user sees
  ctx.translate(canvas.width, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", quality);
}
