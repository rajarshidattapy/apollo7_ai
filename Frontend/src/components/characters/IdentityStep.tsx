"use client";

import type { MockCharacter } from "@/lib/mock/session-characters";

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
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
          Casting booth · Step 01
        </p>
        <h2 className="mt-2 font-display text-4xl text-paper md:text-5xl">
          Identity
        </h2>
        <p className="mt-3 text-sm text-muted">
          Name the character the Director will keep consistent across scenes.
        </p>
      </header>

      <label className="block">
        <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
          Name
        </span>
        <input
          value={draft.name}
          onChange={(e) => onChange({ ...draft, name: e.target.value })}
          placeholder="Maya Chen"
          className="mt-2 w-full border border-line bg-ink px-4 py-3 font-display text-2xl text-paper outline-none placeholder:text-muted/40 focus:border-accent"
          autoFocus
        />
      </label>

      <label className="block">
        <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
          Role
        </span>
        <input
          value={draft.role}
          onChange={(e) => onChange({ ...draft, role: e.target.value })}
          placeholder="Lead · Witness · Antagonist"
          className="mt-2 w-full border border-line bg-ink px-4 py-3 text-sm text-paper outline-none placeholder:text-muted/40 focus:border-accent"
        />
      </label>

      <label className="block">
        <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
          Notes
        </span>
        <textarea
          value={draft.notes}
          onChange={(e) => onChange({ ...draft, notes: e.target.value })}
          rows={4}
          placeholder="Costume, age band, continuity notes…"
          className="mt-2 w-full resize-none border border-line bg-ink px-4 py-3 text-sm leading-relaxed text-paper outline-none placeholder:text-muted/40 focus:border-accent"
        />
      </label>

      <div className="flex flex-wrap gap-3 pt-2">
        <button
          type="button"
          onClick={onCancel}
          className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:border-paper hover:text-paper"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={!canNext}
          onClick={onNext}
          className="border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:cursor-not-allowed disabled:opacity-30"
        >
          Continue to plates
        </button>
      </div>
    </div>
  );
}
