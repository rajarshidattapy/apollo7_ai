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
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white">Story Library</h1>
          <p className="mt-2 text-zinc-400">All your generated audio stories in one place.</p>
        </div>
        <Link
          href="/studio"
          className="rounded-lg bg-orpheus-600 px-4 py-2 text-sm font-medium text-white hover:bg-orpheus-500"
        >
          + New Story
        </Link>
      </div>

      {loading && (
        <div className="flex items-center justify-center py-20 text-zinc-500">
          Loading stories...
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-6 text-center">
          <p className="text-red-400">{error}</p>
          <Link href="/studio" className="mt-4 inline-block text-sm text-orpheus-400 hover:underline">
            Create your first story →
          </Link>
        </div>
      )}

      {!loading && !error && stories.length === 0 && (
        <div className="rounded-xl border border-pocket-border bg-pocket-card p-12 text-center">
          <p className="text-4xl">📚</p>
          <p className="mt-4 text-lg font-medium text-white">No stories yet</p>
          <p className="mt-2 text-zinc-400">Head to the Studio to generate your first audio story.</p>
          <Link
            href="/studio"
            className="mt-6 inline-block rounded-lg bg-orpheus-600 px-6 py-2.5 text-sm font-medium text-white"
          >
            Open Studio
          </Link>
        </div>
      )}

      {!loading && stories.length > 0 && (
        <div className="space-y-4">
          {stories.map((story) => (
            <article
              key={story.id}
              className="rounded-xl border border-pocket-border bg-pocket-card p-6 transition-colors hover:border-orpheus-600/30"
            >
              <div className="mb-2 flex items-start justify-between">
                <h2 className="text-lg font-semibold text-white">{story.title}</h2>
                <time className="text-xs text-zinc-500">
                  {new Date(story.created_at).toLocaleDateString()}
                </time>
              </div>
              <p className="mb-3 text-sm text-zinc-500">Prompt: {story.prompt}</p>
              <p className="line-clamp-3 text-sm text-zinc-400">{story.content}</p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
