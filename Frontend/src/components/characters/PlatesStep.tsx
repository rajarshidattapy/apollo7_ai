"use client";

import { useRef, useState } from "react";
import { PlateChip } from "@/components/characters/PlateChip";
import { LiveBooth } from "@/components/characters/LiveBooth";
import {
  PLATE_META,
  clearPlate,
  compressImageToDataUrl,
  plateLabel,
  platePrompt,
  requiredPlatesComplete,
  withPlate,
  type MockCharacter,
  type PlateAngle,
} from "@/lib/mock/session-characters";

type CaptureMode = "upload" | "live";

export function PlatesStep({
  draft,
  onChange,
  onBack,
  onNext,
}: {
  draft: MockCharacter;
  onChange: (next: MockCharacter) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  const firstEmpty =
    draft.plates.find((p) => p.required && !p.dataUrl)?.angle ?? "front";
  const [activeAngle, setActiveAngle] = useState<PlateAngle>(firstEmpty);
  const [mode, setMode] = useState<CaptureMode>("upload");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const activePlate = draft.plates.find((p) => p.angle === activeAngle);
  const canNext = requiredPlatesComplete(draft.plates);

  async function applyImage(dataUrl: string, source: "upload" | "camera") {
    const next = withPlate(draft, activeAngle, dataUrl, source);
    onChange(next);
    const nextEmpty = next.plates.find((p) => p.required && !p.dataUrl);
    if (nextEmpty) setActiveAngle(nextEmpty.angle);
  }

  async function onFile(file: File | null) {
    if (!file || !file.type.startsWith("image/")) return;
    setBusy(true);
    try {
      const dataUrl = await compressImageToDataUrl(file);
      await applyImage(dataUrl, "upload");
    } finally {
      setBusy(false);
    }
  }

  async function onLiveCapture(dataUrl: string) {
    setBusy(true);
    try {
      const compressed = await compressImageToDataUrl(dataUrl);
      await applyImage(compressed, "camera");
    } finally {
      setBusy(false);
    }
  }

  function clearActive() {
    onChange(clearPlate(draft, activeAngle));
  }

  return (
    <div className="flex w-full flex-col gap-6 lg:flex-row lg:gap-10">
      <div className="min-w-0 flex-1">
        <header className="mb-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sun">
            Casting booth · Step 02
          </p>
          <h2 className="mt-2 font-display text-4xl text-arena-parchment md:text-5xl">
            Face plates
          </h2>
          <p className="mt-3 max-w-md text-sm text-arena-sepia">
            Lock the face from required angles. Upload stills or snap in the live
            booth — same DNA either way.
          </p>
        </header>

        <div className="mb-4 flex flex-wrap gap-2">
          {PLATE_META.map((m) => {
            const plate = draft.plates.find((p) => p.angle === m.angle);
            return (
              <PlateChip
                key={m.angle}
                angle={m.angle}
                required={m.required}
                filled={Boolean(plate?.dataUrl)}
                active={activeAngle === m.angle}
                onClick={() => setActiveAngle(m.angle)}
              />
            );
          })}
        </div>

        <div className="mb-4 flex gap-2">
          <button
            type="button"
            onClick={() => setMode("upload")}
            className={`border px-3 py-2 font-mono text-[10px] uppercase tracking-[0.14em] ${
              mode === "upload"
                ? "border-arena-sun text-arena-sun"
                : "border-arena-line-dark text-arena-sepia hover:text-arena-parchment"
            }`}
          >
            Upload
          </button>
          <button
            type="button"
            onClick={() => setMode("live")}
            className={`border px-3 py-2 font-mono text-[10px] uppercase tracking-[0.14em] ${
              mode === "live"
                ? "border-arena-sun text-arena-sun"
                : "border-arena-line-dark text-arena-sepia hover:text-arena-parchment"
            }`}
          >
            Live booth
          </button>
        </div>

        {mode === "live" ? (
          <LiveBooth
            activeAngle={activeAngle}
            onCapture={(url) => void onLiveCapture(url)}
          />
        ) : (
          <div className="flex flex-col gap-3">
            <button
              type="button"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                void onFile(e.dataTransfer.files?.[0] ?? null);
              }}
              className="flex min-h-[220px] flex-col items-center justify-center gap-3 border border-dashed border-arena-line-dark bg-arena-charcoal/60 px-6 py-10 text-center transition hover:border-arena-sun disabled:opacity-50 cutout"
            >
              {activePlate?.dataUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={activePlate.dataUrl}
                  alt={plateLabel(activeAngle)}
                  className="max-h-48 object-contain"
                />
              ) : (
                <>
                  <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sun">
                    Drop or choose · {plateLabel(activeAngle)}
                  </p>
                  <p className="max-w-xs text-sm text-arena-sepia">
                    {platePrompt(activeAngle)}
                  </p>
                </>
              )}
            </button>
            <input
              ref={inputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                void onFile(e.target.files?.[0] ?? null);
                e.target.value = "";
              }}
            />
            {activePlate?.dataUrl ? (
              <button
                type="button"
                onClick={clearActive}
                className="self-start font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia hover:text-arena-sun"
              >
                Clear plate
              </button>
            ) : null}
          </div>
        )}

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onBack}
            className="border border-arena-line-dark px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-arena-sepia hover:border-arena-parchment hover:text-arena-parchment"
          >
            Back
          </button>
          <button
            type="button"
            disabled={!canNext}
            onClick={onNext}
            className="border border-arena-sun bg-arena-sun px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-arena-charcoal disabled:cursor-not-allowed disabled:opacity-30"
          >
            Review lock
          </button>
        </div>
      </div>

      <aside className="w-full shrink-0 lg:w-[18rem]">
        <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sepia">
          Lock strength
        </p>
        <p className="mt-2 font-display text-5xl text-arena-parchment">
          {draft.lockStrength}
          <span className="text-2xl text-arena-sepia">%</span>
        </p>
        <div className="mt-3 h-1 w-full bg-arena-line-dark">
          <div
            className="h-full bg-arena-sun transition-[width] duration-500"
            style={{ width: `${draft.lockStrength}%` }}
          />
        </div>
        <p className="mt-4 text-xs leading-relaxed text-arena-sepia">
          Required plates: Front, ¾ L/R, Profile L/R. Expression and Mapper are
          optional continuity.
        </p>
      </aside>
    </div>
  );
}
