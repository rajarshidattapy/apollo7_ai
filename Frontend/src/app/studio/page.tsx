"use client";

import { useState } from "react";
import { generateStory } from "@/lib/api";

export default function StudioPage() {
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await generateStory(prompt);
      setResult(data.story);
    } catch {
      setError("Failed to generate story. Make sure Backend & GenAI services are running.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white">Story Studio</h1>
        <p className="mt-2 text-zinc-400">
          Describe your story idea and let OrpheusAI generate an audio-ready script.
        </p>
      </div>

      <form onSubmit={handleGenerate} className="space-y-6">
        <div>
          <label htmlFor="prompt" className="mb-2 block text-sm font-medium text-zinc-300">
            Story Prompt
          </label>
          <textarea
            id="prompt"
            rows={5}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="A young musician discovers a hidden melody that unlocks memories from a forgotten world..."
            className="w-full rounded-xl border border-pocket-border bg-pocket-card px-4 py-3 text-white placeholder-zinc-600 outline-none transition-colors focus:border-orpheus-500"
          />
        </div>

        <button
          type="submit"
          disabled={loading || !prompt.trim()}
          className="rounded-xl bg-gradient-to-r from-orpheus-600 to-orpheus-500 px-6 py-3 font-semibold text-white transition-opacity disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Generating..." : "Generate Story"}
        </button>
      </form>

      {error && (
        <div className="mt-6 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-8">
          <h2 className="mb-4 text-lg font-semibold text-white">Generated Script</h2>
          <div className="rounded-xl border border-pocket-border bg-pocket-card p-6">
            <p className="whitespace-pre-wrap text-zinc-300">{result}</p>
          </div>
        </div>
      )}
    </div>
  );
}
