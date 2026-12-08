"use client";

/** Roomier Director status / error panel — wraps long messages instead of clipping. */
export function DirectorNotice({
  title = "Director",
  body,
  tone = "neutral",
  meta,
}: {
  title?: string;
  body: string;
  tone?: "neutral" | "alert" | "ok";
  meta?: string | null;
}) {
  const toneClass =
    tone === "alert"
      ? "border-arena-sun/55 bg-arena-sun/10 text-arena-parchment"
      : tone === "ok"
        ? "border-heat-ok/40 bg-heat-ok/10 text-arena-parchment"
        : "border-arena-line-dark bg-arena-charcoal/60 text-arena-parchment";

  return (
    <div
      role={tone === "alert" ? "alert" : "status"}
      className={`min-h-[5.5rem] w-full border px-5 py-4 ${toneClass}`}
    >
      <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-arena-sepia">
        {title}
      </p>
      <p className="mt-2 max-w-none whitespace-pre-wrap break-words text-[15px] leading-relaxed">
        {body}
      </p>
      {meta ? (
        <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sun">
          {meta}
        </p>
      ) : null}
    </div>
  );
}
