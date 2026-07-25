"use client";

import { useEffect, useState } from "react";
import { listStories, type Story } from "@/lib/api";
import Link from "next/link";

export default function LibraryPage() {
  const [stories, setStories] = useState<Story[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listStories()
      .then((data) => setStories(data.stories))
      .catch(() => setError("Could not load stories. Is the backend running?"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="mx-auto max-w-3xl px-6 py-16 md:px-10 md:py-20">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sun">
            Memory
          </p>
          <h1 className="mt-2 font-display text-5xl leading-none text-arena-parchment">
            Library
          </h1>
          <p className="mt-4 text-sm text-arena-sepia">
            Generated seeds and scripts held for production.
          </p>
        </div>
        <Link
          href="/projects"
          className="border border-arena-sun bg-arena-sun px-4 py-2 font-mono text-[11px] uppercase tracking-[0.16em] text-arena-charcoal hover:bg-arena-sun-deep"
        >
          New story
        </Link>
      </div>

      {loading ? (
        <div className="mt-16 flex items-center gap-3">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
          </span>
          <p className="font-display text-xl text-arena-parchment">
            Reading memory graph…
          </p>
        </div>
      ) : null}

      {error ? (
        <div className="mt-10 border border-arena-sun/40 bg-arena-sun/10 p-6">
          <p className="text-sm text-arena-parchment">{error}</p>
          <Link
            href="/projects"
            className="mt-4 inline-block font-mono text-[11px] uppercase tracking-[0.16em] text-arena-sun"
          >
            Create first story →
          </Link>
        </div>
      ) : null}

      {!loading && !error && stories.length === 0 ? (
        <div className="mt-12 border border-arena-line-dark bg-arena-ink p-10 cutout">
          <p className="font-display text-3xl text-arena-parchment">No stories yet</p>
          <p className="mt-3 max-w-sm text-sm text-arena-sepia">
            Open Studio and give the Director a premise to begin.
          </p>
          <Link
            href="/projects"
            className="mt-6 inline-flex border border-arena-line-dark px-4 py-2 font-mono text-[11px] uppercase tracking-[0.16em] text-arena-parchment hover:border-arena-sun hover:text-arena-sun"
          >
            Open Studio
          </Link>
        </div>
      ) : null}

      {!loading && stories.length > 0 ? (
        <ul className="mt-10 divide-y divide-arena-line-dark border border-arena-line-dark">
          {stories.map((story) => (
            <li key={story.id} className="bg-arena-ink px-5 py-5">
              <div className="flex items-start justify-between gap-4">
                <h2 className="font-display text-2xl text-arena-parchment">
                  {story.title}
                </h2>
                <time className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                  {new Date(story.created_at).toLocaleDateString()}
                </time>
              </div>
              <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                Prompt
              </p>
              <p className="mt-1 text-sm text-arena-sepia">{story.prompt}</p>
              <p className="mt-3 line-clamp-3 text-sm text-arena-parchment/80">
                {story.content}
              </p>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
