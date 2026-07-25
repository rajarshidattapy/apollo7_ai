import Link from "next/link";

export default function StubPage({
  title,
  line,
}: {
  title: string;
  line: string;
}) {
  return (
    <div className="relative flex flex-1 flex-col justify-end px-8 pb-20 pt-28 md:px-16 lg:px-20">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,rgba(225,6,0,0.12),transparent_45%)]" />
      <p className="font-mono text-[10px] uppercase tracking-[0.25em] text-accent">
        Constellation
      </p>
      <h1 className="mt-3 max-w-3xl font-display text-5xl leading-none text-paper md:text-7xl">
        {title}
      </h1>
      <p className="mt-6 max-w-md text-sm leading-relaxed text-muted">{line}</p>
      <div className="mt-10 h-px w-24 bg-accent" />
      <Link
        href="/projects"
        className="mt-8 inline-flex w-fit font-mono text-[11px] uppercase tracking-[0.18em] text-paper underline-offset-4 hover:text-accent hover:underline"
      >
        Return to Projects
      </Link>
    </div>
  );
}
