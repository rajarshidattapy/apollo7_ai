"use client";

import { useSessionProduction } from "@/lib/mock/use-session-production";
import { queueExport } from "@/lib/mock/session-production";
import {
  StudioButton,
  StudioLinkButton,
} from "@/components/studio/StudioControls";

export default function ExportsPage() {
  const { production, update, reset } = useSessionProduction();

  if (!production) {
    return (
      <div className="relative flex flex-1 flex-col justify-center px-8 py-20 md:px-16">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_30%_20%,rgba(212,114,42,0.1),transparent_45%)]"
          aria-hidden
        />
        <div className="relative z-10">
          <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
            Exports
          </p>
          <h1 className="mt-4 font-arena-display text-[clamp(2.75rem,6vw,4.5rem)] font-medium leading-[0.95] tracking-[-0.03em] text-arena-parchment">
            Nothing queued
          </h1>
          <p className="mt-5 max-w-md text-base font-light leading-relaxed text-arena-sepia">
            Start a production and approve scenes, then export deliverables.
            Session data clears on refresh.
          </p>
          <StudioLinkButton href="/projects" className="mt-10 px-6 py-3">
            Feed a story
          </StudioLinkButton>
        </div>
      </div>
    );
  }

  const canExport =
    production.stage === "export" ||
    production.stage === "complete" ||
    production.scenes.every((s) => s.status === "approved");

  return (
    <div className="relative mx-auto w-full max-w-3xl px-6 py-16 md:px-10">
      <div
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_80%_0%,rgba(212,114,42,0.08),transparent_40%)]"
        aria-hidden
      />
      <div className="relative z-10">
        <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Exports
        </p>
        <h1 className="mt-3 font-arena-display text-5xl font-medium tracking-[-0.02em] text-arena-parchment">
          {production.title}
        </h1>
        <p className="mt-3 text-sm font-light text-arena-sepia">
          Session-only deliverables for this mock production.
        </p>

        {canExport && production.exports.length === 0 ? (
          <div className="mt-10 flex flex-wrap gap-2">
            {(["Movie", "Trailer", "Reel", "Podcast"] as const).map(
              (format) => (
                <StudioButton
                  key={format}
                  type="button"
                  variant="secondary"
                  onClick={() => update(queueExport(production, format))}
                >
                  Export {format}
                </StudioButton>
              ),
            )}
          </div>
        ) : null}

        {production.exports.length === 0 ? (
          <p className="mt-10 text-sm font-light text-arena-sepia">
            {canExport
              ? "Choose a format above."
              : "Approve all scenes in Production before exporting."}
          </p>
        ) : (
          <ul className="mt-10 space-y-3">
            {production.exports.map((ex) => (
              <li
                key={ex.id}
                className="flex flex-wrap items-center justify-between gap-4 bg-[#0c0b09]/80 px-5 py-5"
              >
                <div>
                  <p className="font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-parchment">
                    {ex.title}
                  </p>
                  <p className="mt-1 font-arena-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                    {ex.format} · {ex.status} ·{" "}
                    {new Date(ex.createdAt).toLocaleTimeString()}
                  </p>
                </div>
                <StudioButton
                  type="button"
                  onClick={() => {
                    const blob = new Blob(
                      [
                        `Apollo7 mock export\n${ex.title}\n${production.sourceStory.slice(0, 400)}…\n`,
                      ],
                      { type: "text/plain" },
                    );
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `${ex.format}-${production.id}.txt`;
                    a.click();
                    URL.revokeObjectURL(url);
                  }}
                >
                  Download
                </StudioButton>
              </li>
            ))}
          </ul>
        )}

        <div className="mt-12 flex flex-wrap gap-3">
          <StudioLinkButton href="/production" variant="ghost">
            ← Production
          </StudioLinkButton>
          <StudioButton type="button" variant="ghost" onClick={reset}>
            Reset session
          </StudioButton>
        </div>
      </div>
    </div>
  );
}
