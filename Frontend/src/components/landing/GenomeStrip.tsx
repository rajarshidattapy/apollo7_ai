"use client";

const stages = [
  "Story",
  "Screenplay",
  "Planning",
  "Generation",
  "Review",
  "AI Critic",
  "Correction",
  "Assembly",
  "Export",
];

/** Horizontal production genome — order carries meaning. */
export function GenomeStrip() {
  return (
    <div className="relative">
      <div className="flex gap-0 overflow-x-auto border-y border-line px-6 md:px-14 lg:px-20">
        {stages.map((stage, i) => {
          const lit = i < 5;
          const current = i === 4;
          return (
            <div
              key={stage}
              className="relative flex min-w-[160px] flex-1 flex-col border-r border-line px-5 py-10 last:border-r-0"
            >
              <span className="font-mono text-[10px] text-muted">
                {String(i + 1).padStart(2, "0")}
              </span>
              <p
                className={`mt-3 font-display text-2xl leading-none ${
                  lit ? "text-paper" : "text-muted"
                }`}
              >
                {stage}
              </p>
              <div className="mt-6 h-1 w-full bg-line">
                <div
                  className={`h-full ${
                    current
                      ? "w-2/3 animate-heartbeat bg-arena-sun"
                      : lit
                        ? "w-full bg-arena-sun"
                        : "w-0"
                  }`}
                />
              </div>
              {current ? (
                <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sun">
                  Active
                </p>
              ) : lit ? (
                <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                  Illuminated
                </p>
              ) : (
                <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.16em] text-muted/50">
                  Ahead
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
