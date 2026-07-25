"use client";

import Link from "next/link";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import { queueExport } from "@/lib/mock/session-production";

export default function ExportsPage() {
  const { production, update, reset } = useSessionProduction();

  if (!production) {
    return (
      <div className="flex flex-1 flex-col justify-center px-8 py-20 md:px-16">
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
          Exports
        </p>
        <h1 className="mt-3 font-display text-5xl text-paper">Nothing queued</h1>
        <p className="mt-4 max-w-md text-muted">
          Start a production and approve scenes, then export. Session data clears
          on refresh.
        </p>
        <Link
          href="/projects"
          className="mt-8 inline-flex w-fit border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.16em] text-paper"
        >
          Feed a story
        </Link>
      </div>
    );
  }

  const canExport =
    production.stage === "export" ||
    production.stage === "complete" ||
    production.scenes.every((s) => s.status === "approved");

  return (
    <div className="mx-auto w-full max-w-3xl px-6 py-16 md:px-10">
      <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
        Exports
      </p>
      <h1 className="mt-2 font-display text-5xl text-paper">{production.title}</h1>
      <p className="mt-3 text-sm text-muted">
        Session-only deliverables for this mock production.
      </p>

      {canExport && production.exports.length === 0 ? (
        <div className="mt-10 flex flex-wrap gap-2">
          {(["Movie", "Trailer", "Reel", "Podcast"] as const).map((format) => (
            <button
              key={format}
              type="button"
              onClick={() => update(queueExport(production, format))}
              className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper hover:border-accent hover:text-accent"
            >
              Export {format}
            </button>
          ))}
        </div>
      ) : null}

      {production.exports.length === 0 ? (
        <p className="mt-10 text-sm text-muted">
          {canExport
            ? "Choose a format above."
            : "Approve all scenes in Production before exporting."}
        </p>
      ) : (
        <ul className="mt-10 divide-y divide-line border border-line">
          {production.exports.map((ex) => (
            <li
              key={ex.id}
              className="flex flex-wrap items-center justify-between gap-4 bg-surface px-5 py-5"
            >
              <div>
                <p className="font-display text-2xl text-paper">{ex.title}</p>
                <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-muted">
                  {ex.format} · {ex.status} ·{" "}
                  {new Date(ex.createdAt).toLocaleTimeString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  const blob = new Blob(
                    [
                      `OrpheusAI mock export\n${ex.title}\n${production.sourceStory.slice(0, 400)}…\n`,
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
                className="border border-accent bg-accent px-4 py-2 font-mono text-[11px] uppercase tracking-[0.14em] text-paper"
              >
                Download
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-10 flex flex-wrap gap-4">
        <Link
          href="/production"
          className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper underline-offset-4 hover:text-accent hover:underline"
        >
          ← Production
        </Link>
        <button
          type="button"
          onClick={reset}
          className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted hover:text-accent"
        >
          Reset session
        </button>
      </div>
    </div>
  );
}
