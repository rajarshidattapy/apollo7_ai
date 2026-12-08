"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CHARACTERS_EVENT,
  clearAllCharacters,
  deleteCharacter,
  loadCharacters,
  saveCharacter,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function useSessionCharacters() {
  const [characters, setCharacters] = useState<MockCharacter[]>([]);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(() => {
    setCharacters(loadCharacters());
    setReady(true);
  }, []);

  useEffect(() => {
    refresh();
    const onEvt = () => refresh();
    window.addEventListener(CHARACTERS_EVENT, onEvt);
    window.addEventListener("storage", onEvt);
    return () => {
      window.removeEventListener(CHARACTERS_EVENT, onEvt);
      window.removeEventListener("storage", onEvt);
    };
  }, [refresh]);

  const upsert = useCallback((character: MockCharacter) => {
    saveCharacter(character);
    setCharacters(loadCharacters());
  }, []);

  const remove = useCallback((id: string) => {
    deleteCharacter(id);
    setCharacters(loadCharacters());
  }, []);

  const clearAll = useCallback(() => {
    clearAllCharacters();
    setCharacters([]);
  }, []);

  return {
    characters,
    ready,
    refresh,
    upsert,
    remove,
    clearAll,
  };
}
