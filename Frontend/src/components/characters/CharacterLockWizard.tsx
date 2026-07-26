"use client";

import { useAuth } from "@clerk/nextjs";
import { useState } from "react";
import { IdentityStep } from "@/components/characters/IdentityStep";
import { SourceCaptureStep } from "@/components/characters/SourceCaptureStep";
import { LockReviewStep } from "@/components/characters/LockReviewStep";
import { ensureCastingProjectId, formatApiError, lockCharacter, preferredBackendProjectId } from "@/lib/api";
import {
  confirmLock,
  type MockCharacter,
} from "@/lib/mock/session-characters";

type WizardStep = "identity" | "source" | "review";

const STEPS: { id: WizardStep; label: string }[] = [
  { id: "identity", label: "01 Identity" },
  { id: "source", label: "02 Source" },
  { id: "review", label: "03 Review" },
];

export function CharacterLockWizard({
  draft,
  onChange,
  onCancel,
  onComplete,
}: {
  draft: MockCharacter;
  onChange: (next: MockCharacter) => void;
  onCancel: () => void;
  onComplete: (locked: MockCharacter) => void;
}) {
  const { getToken, isSignedIn } = useAuth();
  const [step, setStep] = useState<WizardStep>(
    draft.name.trim() ? "source" : "identity",
  );
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleConfirm() {
    const locked = confirmLock(draft);
    if (!locked || !locked.jobId) return;
    if (!isSignedIn) {
      setError("Sign in to persist this character lock.");
      return;
    }

    setConfirming(true);
    setError(null);
    try {
      const projectId = await ensureCastingProjectId(
        () => getToken(),
        preferredBackendProjectId(locked.projectId),
      );
      const result = await lockCharacter(() => getToken(), projectId, {
        job_id: locked.jobId,
        name: locked.name,
        role: locked.role || "Unassigned",
        notes: locked.notes || undefined,
      });

      onComplete({
        ...locked,
        id: result.character_id,
        projectId: result.project_id,
        status: "locked",
        lockStrength: 100,
        assets: {
          source: result.assets.source ?? locked.assets.source,
          normalized: result.assets.normalized ?? locked.assets.normalized,
          angle_grid: result.assets.angle_grid ?? locked.assets.angle_grid,
        },
      });
    } catch (err) {
      setError(
        formatApiError(
          err instanceof Error ? err.message : "",
          "Lock failed",
        ),
      );
    } finally {
      setConfirming(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-arena-line-dark px-6 py-3 md:px-10">
        {STEPS.map((s, i) => {
          const active = s.id === step;
          const idx = STEPS.findIndex((x) => x.id === step);
          const done = i < idx;
          return (
            <span
              key={s.id}
              className={`font-mono text-[10px] uppercase tracking-[0.16em] ${
                active
                  ? "text-arena-sun"
                  : done
                    ? "text-arena-parchment"
                    : "text-arena-sepia"
              }`}
            >
              {s.label}
              {i < STEPS.length - 1 ? (
                <span className="mx-2 text-arena-sepia">/</span>
              ) : null}
            </span>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-8 md:px-10">
        {step === "identity" ? (
          <IdentityStep
            draft={draft}
            onChange={onChange}
            onCancel={onCancel}
            onNext={() => setStep("source")}
          />
        ) : null}
        {step === "source" ? (
          <SourceCaptureStep
            draft={draft}
            onChange={onChange}
            onBack={() => setStep("identity")}
            onNext={() => setStep("review")}
          />
        ) : null}
        {step === "review" ? (
          <LockReviewStep
            draft={draft}
            onBack={() => setStep("source")}
            onConfirm={() => void handleConfirm()}
            confirming={confirming}
            error={error}
          />
        ) : null}
      </div>
    </div>
  );
}
