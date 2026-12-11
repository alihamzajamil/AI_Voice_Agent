import { useEffect, useReducer, useState } from "react";

import { fetchModelHealth } from "../lib/voice-api";
import type { ModelHealth } from "../types/voice";

export function useModelHealth() {
  const [health, setHealth] = useState<ModelHealth | null>();
  const [revision, refresh] = useReducer((previous: number) => previous + 1, 0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;

    async function poll() {
      const result = await fetchModelHealth(
        AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
      ).catch(() => null);
      if (controller.signal.aborted) return;
      setHealth(result);
      timer = setTimeout(poll, 3000);
    }

    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [revision]);

  return { health, refresh };
}
