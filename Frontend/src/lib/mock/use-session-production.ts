"use client";

import { useCallback, useEffect, useState } from "react";
import {
  advanceProduction,
  clearProduction,
  completeActiveGeneration,
  finishRegeneration,
  loadProduction,
  loadShelf,
  saveProduction,
  setActiveProject,
  startProjectFromStory,
  type MockProduction,
} from "@/lib/mock/session-production";

export function useSessionProduction() {
  const [production, setProduction] = useState<MockProduction | null>(null);
  const [projects, setProjects] = useState<MockProduction[]>([]);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(() => {
    const shelf = loadShelf();
    setProjects(shelf.projects);
    setProduction(loadProduction());
    setReady(true);
  }, []);

  useEffect(() => {
    refresh();
    const onStorage = () => refresh();
    window.addEventListener("orpheus:production", onStorage);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("orpheus:production", onStorage);
      window.removeEventListener("storage", onStorage);
    };
  }, [refresh]);

  const update = useCallback((next: MockProduction) => {
    saveProduction(next);
    setProduction(next);
    setProjects(loadShelf().projects);
  }, []);

  const reset = useCallback(() => {
    clearProduction();
    refresh();
  }, [refresh]);

  const selectProject = useCallback(
    (id: string | null) => {
      setActiveProject(id);
      refresh();
    },
    [refresh],
  );

  const startStory = useCallback((story: string) => {
    const p = startProjectFromStory(story);
    setProduction(p);
    setProjects(loadShelf().projects);
    return p;
  }, []);

  const adoptProduction = useCallback((p: MockProduction) => {
    saveProduction(p);
    setProduction(p);
    setProjects(loadShelf().projects);
    return p;
  }, []);

  useEffect(() => {
    if (!production) return;
    // Real Backend screenplay / video job owns timing — skip early mock ticks.
    if (production.videoJobId || production.backendProjectId) return;

    if (production.tick < 3) {
      const t = window.setTimeout(() => {
        update(advanceProduction(production));
      }, 1800);
      return () => window.clearTimeout(t);
    }

    const generating = production.scenes.some((s) => s.status === "generating");
    if (generating) {
      const t = window.setTimeout(() => {
        update(completeActiveGeneration(production));
      }, 2200);
      return () => window.clearTimeout(t);
    }

    const regenerating = production.scenes.some(
      (s) => s.status === "regenerating",
    );
    if (regenerating) {
      const t = window.setTimeout(() => {
        update(finishRegeneration(production));
      }, 2000);
      return () => window.clearTimeout(t);
    }

    if (
      production.stage === "assembly" &&
      production.agents.find((a) => a.id === "assembly")?.state === "running"
    ) {
      const t = window.setTimeout(() => {
        update(advanceProduction(production));
      }, 2000);
      return () => window.clearTimeout(t);
    }
  }, [production, update]);

  return {
    production,
    projects,
    ready,
    update,
    reset,
    refresh,
    selectProject,
    startStory,
    adoptProduction,
  };
}
