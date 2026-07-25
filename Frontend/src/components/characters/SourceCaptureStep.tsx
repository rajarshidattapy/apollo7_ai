"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { AuthedImage } from "@/components/characters/AuthedImage";
import { LiveBooth } from "@/components/characters/LiveBooth";
import {
  createCharacterJob,
  ensureCastingProjectId,
  getCharacterJob,
} from "@/lib/api";
import {
  compressImageToDataUrl,
  rememberCharacterJobId,
  withCharacterJob,
  withCharacterJobResult,
  withSourcePreview,
  type CharacterJobStatus,
  type MockCharacter,
} from "@/lib/mock/session-characters";

type CaptureMode = "upload" | "live";

function dataUrlToFile(dataUrl: string, filename: string): File {
  const [header, base64] = dataUrl.split(",");
  const mime = /data:(.*?);base64/.exec(header)?.[1] ?? "image/jpeg";
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return new File([bytes], filename, { type: mime });
}

function directorLine(status: CharacterJobStatus, stage?: string): string {
  switch (status) {
    case "queued":
      return "Director queued the Casting Agent — identity lock standing by.";
    case "running":
      return stage
        ? `Casting Agent at work: ${stage.replaceAll("_", " ")}.`
        : "Casting Agent normalizing face DNA and building the angle grid…";
    case "failed":
      return "Director could not lock this face. Try another still.";
    case "cancelled":
      return "Identity lock cancelled.";
    default:
      return "Upload or capture one clear front still. The Director builds the rest.";
  }
}

export function SourceCaptureStep({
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
  const { getToken, isSignedIn } = useAuth();
  const [mode, setMode] = useState<CaptureMode>("upload");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stage, setStage] = useState<string>("");
  const inputRef = useRef<HTMLInputElement>(null);

  const jobActive =
    draft.jobStatus === "queued" || draft.jobStatus === "running";
  const jobDone =
    draft.jobStatus === "completed" ||
    draft.jobStatus === "completed_with_warnings";

  useEffect(() => {
    if (!draft.jobId || !jobActive || !isSignedIn) return;

    let cancelled = false;
    const poll = async () => {
      try {
        const status = await getCharacterJob(() => getToken(), draft.jobId!);
        if (cancelled) return;
        setStage(status.stage || "");

        if (
          status.status === "completed" ||
          status.status === "completed_with_warnings"
        ) {
          const assets: {
            source?: string | null;
            normalized?: string | null;
            angle_grid?: string | null;
          } = {};
          if (status.assets) {
            for (const key of ["source", "normalized", "angle_grid"] as const) {
              const link = status.assets[key];
              if (!link?.files_api_url) continue;
              assets[key] = link.files_api_url;
            }
          }
          rememberCharacterJobId(draft.jobId!);
          onChange(
            withCharacterJobResult(
              {
                ...draft,
                projectId: status.project_id ?? draft.projectId,
              },
              status.status,
              assets,
            ),
          );
          return;
        }

        if (
          status.status === "failed" ||
          status.status === "cancelled" ||
          status.status === "deleted"
        ) {
          onChange(
            withCharacterJob(
              draft,
              draft.jobId!,
              status.status === "failed" ? "failed" : "cancelled",
            ),
          );
          setError(
            status.error?.message ||
              "Director could not complete the identity lock.",
          );
          return;
        }

        onChange(withCharacterJob(draft, draft.jobId!, status.status));
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Polling failed");
        }
      }
    };

    void poll();
    const id = window.setInterval(() => void poll(), 4000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- poll against jobId only
  }, [draft.jobId, jobActive, isSignedIn]);

  async function startJobFromFile(file: File) {
    if (!isSignedIn) {
      setError("Sign in so the Director can call the Backend.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const projectId = await ensureCastingProjectId(
        () => getToken(),
        draft.projectId,
      );
      const withProject = { ...draft, projectId };
      const preview = await compressImageToDataUrl(file);
      onChange(withSourcePreview(withProject, preview));
      const accepted = await createCharacterJob(
        () => getToken(),
        file,
        projectId,
        `char-${draft.id}-${Date.now()}`,
      );
      onChange(
        withCharacterJob(
          withSourcePreview(withProject, preview),
          accepted.job_id,
          "queued",
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function onFile(file: File | null) {
    if (!file || !file.type.startsWith("image/")) return;
    await startJobFromFile(file);
  }

  async function onLiveCapture(dataUrl: string) {
    setBusy(true);
    setError(null);
    try {
      const compressed = await compressImageToDataUrl(dataUrl);
      const file = dataUrlToFile(compressed, `${draft.id}-live.jpg`);
      await startJobFromFile(file);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex w-full flex-col gap-6 lg:flex-row lg:gap-10">
      <div className="min-w-0 flex-1">
        <header className="mb-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
            Casting booth · Step 02
          </p>
          <h2 className="mt-2 font-display text-4xl text-paper md:text-5xl">
            Source still
          </h2>
          <p className="mt-3 max-w-md text-sm text-muted">
            One clear front plate. The Director runs the Casting Agent to
            normalize identity and cut the eight-angle grid.
          </p>
        </header>

        <div className="mb-4 flex gap-2">
          {(["upload", "live"] as CaptureMode[]).map((m) => (
            <button
              key={m}
              type="button"
              disabled={busy || jobActive}
              onClick={() => setMode(m)}
              className={`border px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.14em] ${
                mode === m
                  ? "border-accent text-accent"
                  : "border-line text-muted hover:text-paper"
              }`}
            >
              {m === "upload" ? "Upload" : "Live booth"}
            </button>
          ))}
        </div>

        {mode === "upload" ? (
          <div
            className="flex min-h-[280px] cursor-pointer flex-col items-center justify-center border border-dashed border-line bg-charcoal/40 px-6 py-10 transition hover:border-accent/50"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void onFile(e.dataTransfer.files?.[0] ?? null);
            }}
            onClick={() => inputRef.current?.click()}
          >
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
              {busy ? "Handing still to Director…" : "Drop image or click to browse"}
            </p>
            <input
              ref={inputRef}
              type="file"
              accept="image/*"
              className="hidden"
              disabled={busy || jobActive}
              onChange={(e) => void onFile(e.target.files?.[0] ?? null)}
            />
          </div>
        ) : (
          <LiveBooth
            activeAngle="front"
            onCapture={(url) => void onLiveCapture(url)}
          />
        )}

        <div className="mt-5 border border-line bg-ink/60 px-4 py-3">
          <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
            Director
          </p>
          <p className="mt-1 text-sm text-paper">
            {directorLine(draft.jobStatus, stage)}
          </p>
          {jobActive ? (
            <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-accent">
              Job {draft.jobId?.slice(0, 8)}… · {draft.jobStatus}
            </p>
          ) : null}
          {error ? (
            <p className="mt-2 text-sm text-red-300">{error}</p>
          ) : null}
        </div>

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onBack}
            className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:border-paper hover:text-paper"
          >
            Back
          </button>
          <button
            type="button"
            disabled={!jobDone}
            onClick={onNext}
            className="border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:cursor-not-allowed disabled:opacity-30"
          >
            Review lock
          </button>
        </div>
      </div>

      <aside className="w-full shrink-0 lg:w-72">
        <p className="mb-2 font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
          Preview
        </p>
        <div className="aspect-[3/4] overflow-hidden border border-line bg-charcoal">
          {draft.assets.normalized ? (
            <AuthedImage
              src={draft.assets.normalized}
              alt="Normalized preview"
              className="h-full w-full object-cover"
            />
          ) : draft.sourcePreviewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={draft.sourcePreviewUrl}
              alt="Source preview"
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full items-center justify-center px-4 text-center font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
              Awaiting still
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
