"use client";

import { Suspense } from "react";
import { CharacterLibrary } from "@/components/characters/CharacterLibrary";

export default function CharactersPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-1 items-center justify-center">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-arena-sepia">
            Loading cast…
          </p>
        </div>
      }
    >
      <CharacterLibrary />
    </Suspense>
  );
}
