import Link from "next/link";

export function Hero() {
  return (
    <section className="py-20 text-center sm:py-28">
      <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-pocket-border bg-pocket-card px-4 py-1.5 text-sm text-zinc-400">
        <span className="h-2 w-2 animate-pulse rounded-full bg-green-400" />
        PocketFM Hackathon 2026
      </div>

      <h1 className="mx-auto max-w-4xl text-4xl font-bold tracking-tight text-white sm:text-6xl">
        AI-Powered Audio{" "}
        <span className="bg-gradient-to-r from-orpheus-400 to-pocket-accent bg-clip-text text-transparent">
          Storytelling
        </span>
      </h1>

      <p className="mx-auto mt-6 max-w-2xl text-lg text-zinc-400">
        Transform ideas into immersive audio experiences. Generate scripts, voices, and
        narratives powered by GenAI — built for the next generation of PocketFM creators.
      </p>

      <div className="mt-10 flex flex-col items-center justify-center gap-4 sm:flex-row">
        <Link
          href="/studio"
          className="w-full rounded-xl bg-gradient-to-r from-orpheus-600 to-orpheus-500 px-8 py-3.5 text-base font-semibold text-white shadow-lg shadow-orpheus-600/25 transition-all hover:shadow-orpheus-600/40 sm:w-auto"
        >
          Open Studio
        </Link>
        <Link
          href="/library"
          className="w-full rounded-xl border border-pocket-border bg-pocket-card px-8 py-3.5 text-base font-semibold text-white transition-colors hover:border-zinc-600 sm:w-auto"
        >
          Browse Library
        </Link>
      </div>
    </section>
  );
}
