"use client";

import type { MockCharacter } from "@/lib/mock/session-characters";
import {
  StudioButton,
  StudioInput,
  StudioLabel,
  StudioTextarea,
} from "@/components/studio/StudioControls";

export function IdentityStep({
  draft,
  onChange,
  onNext,
  onCancel,
}: {
  draft: MockCharacter;
  onChange: (next: MockCharacter) => void;
  onNext: () => void;
  onCancel: () => void;
}) {
  const canNext = draft.name.trim().length > 0;

  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-6">
      <header>
        <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Casting booth · Step 01
        </p>
        <h2 className="mt-2 font-arena-display text-4xl font-medium tracking-[-0.02em] text-arena-parchment md:text-5xl">
          Identity
        </h2>
        <p className="mt-3 text-sm font-light text-arena-sepia">
          Name the character the Director will keep consistent across scenes.
        </p>
      </header>

      <div>
        <StudioLabel htmlFor="cast-name">Name</StudioLabel>
        <StudioInput
          id="cast-name"
          value={draft.name}
          onChange={(e) => onChange({ ...draft, name: e.target.value })}
          placeholder="Maya Chen"
          className="font-arena-display text-2xl font-medium tracking-[-0.02em]"
          autoFocus
        />
      </div>

      <div>
        <StudioLabel htmlFor="cast-role">Role</StudioLabel>
        <StudioInput
          id="cast-role"
          value={draft.role}
          onChange={(e) => onChange({ ...draft, role: e.target.value })}
          placeholder="Lead · Witness · Antagonist"
        />
      </div>

      <div>
        <StudioLabel htmlFor="cast-notes">Notes</StudioLabel>
        <StudioTextarea
          id="cast-notes"
          value={draft.notes}
          onChange={(e) => onChange({ ...draft, notes: e.target.value })}
          rows={4}
          placeholder="Costume, age band, continuity notes…"
          className="font-arena-sans text-[15px] font-light md:text-[15px]"
        />
      </div>

      <div className="flex flex-wrap gap-3 pt-2">
        <StudioButton type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </StudioButton>
        <StudioButton type="button" disabled={!canNext} onClick={onNext}>
          Continue to plates
        </StudioButton>
      </div>
    </div>
  );
}
