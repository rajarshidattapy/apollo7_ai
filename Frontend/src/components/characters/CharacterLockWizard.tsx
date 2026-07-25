"use client";

import { useState } from "react";
import { IdentityStep } from "@/components/characters/IdentityStep";
import { PlatesStep } from "@/components/characters/PlatesStep";
import { LockReviewStep } from "@/components/characters/LockReviewStep";
import {
  confirmLock,
  type MockCharacter,
} from "@/lib/mock/session-characters";

type WizardStep = "identity" | "plates" | "review";

const STEPS: { id: WizardStep; label: string }[] = [
  { id: "identity", label: "01 Identity" },
  { id: "plates", label: "02 Plates" },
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
  const [step, setStep] = useState<WizardStep>(
    draft.name.trim() ? "plates" : "identity",
  );

  function handleConfirm() {
    const locked = confirmLock(draft);
    if (!locked) return;
    onComplete(locked);
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-3 md:px-10">
        {STEPS.map((s, i) => {
          const active = s.id === step;
          const idx = STEPS.findIndex((x) => x.id === step);
          const done = i < idx;
          return (
            <span
              key={s.id}
              className={`font-mono text-[10px] uppercase tracking-[0.16em] ${
                active
                  ? "text-accent"
                  : done
                    ? "text-paper"
                    : "text-muted"
              }`}
            >
              {s.label}
              {i < STEPS.length - 1 ? (
                <span className="mx-2 text-line">/</span>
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
            onNext={() => setStep("plates")}
          />
        ) : null}
        {step === "plates" ? (
          <PlatesStep
            draft={draft}
            onChange={onChange}
            onBack={() => setStep("identity")}
            onNext={() => setStep("review")}
          />
        ) : null}
        {step === "review" ? (
          <LockReviewStep
            draft={draft}
            onBack={() => setStep("plates")}
            onConfirm={handleConfirm}
          />
        ) : null}
      </div>
    </div>
  );
}
