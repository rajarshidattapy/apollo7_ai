"use client";

import Link from "next/link";
import {
  plateLabel,
  portraitFrom,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function CharacterDetail({
  character,
  onDelete,
  onRelock,
}: {
  character: MockCharacter;
  onDelete: () => void;
  onRelock: () => void;
}) {
  const portrait = portraitFrom(character);

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-8 md:px-10">
      <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
        Character lock
      </p>
      <div className="mt-4 flex flex-col gap-8 lg:flex-row">
        <div className="w-full max-w-sm shrink-0">
          <div className="aspect-[3/4] overflow-hidden border border-line bg-charcoal cutout">
            {portrait ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={portrait}
                alt={character.name}
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[10px] uppercase tracking-[0.16em] text-muted">
                No portrait
              </div>
            )}
          </div>
        </div>

        <div className="min-w-0 flex-1">
          <h1 className="font-display text-5xl text-paper md:text-6xl">
            {character.name}
          </h1>
          <p className="mt-2 font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
            {character.role || "Unassigned role"} · {character.status}
          </p>

          <dl className="mt-8 grid gap-4 border-t border-line pt-6 font-mono text-[10px] uppercase tracking-[0.14em] sm:grid-cols-2">
            <div>
              <dt className="text-muted">Consistency</dt>
              <dd className="mt-1 font-display text-3xl normal-case tracking-normal text-accent">
                {character.lockStrength}%
              </dd>
            </div>
            <div>
              <dt className="text-muted">Plates locked</dt>
              <dd className="mt-1 font-display text-3xl normal-case tracking-normal text-paper">
                {character.plates.filter((p) => p.dataUrl).length}/
                {character.plates.length}
              </dd>
            </div>
            <div>
              <dt className="text-muted">Created</dt>
              <dd className="mt-1 text-paper">
                {new Date(character.createdAt).toLocaleString()}
              </dd>
            </div>
            <div>
              <dt className="text-muted">Scenes</dt>
              <dd className="mt-1 text-paper">— placeholder</dd>
            </div>
          </dl>

          {character.notes ? (
            <div className="mt-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                Notes
              </p>
              <p className="mt-2 text-sm leading-relaxed text-paper/90">
                {character.notes}
              </p>
            </div>
          ) : null}

          <div className="mt-8">
            <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
              Plate set
            </p>
            <ul className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-4">
              {character.plates.map((p) => (
                <li key={p.angle} className="border border-line bg-ink">
                  <div className="aspect-square overflow-hidden bg-charcoal">
                    {p.dataUrl ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={p.dataUrl}
                        alt={plateLabel(p.angle)}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center font-mono text-[7px] uppercase text-muted">
                        —
                      </div>
                    )}
                  </div>
                  <p className="truncate border-t border-line px-1.5 py-1 font-mono text-[7px] uppercase tracking-[0.1em] text-muted">
                    {plateLabel(p.angle)}
                  </p>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-10 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={onRelock}
              className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper hover:border-accent hover:text-accent"
            >
              Re-open lock session
            </button>
            <button
              type="button"
              onClick={onDelete}
              className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:border-accent hover:text-accent"
            >
              Remove from cast
            </button>
            <Link
              href="/production"
              className="border border-accent bg-accent px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper"
            >
              Open production
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
