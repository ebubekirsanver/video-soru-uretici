"use client";

import { useCallback, useEffect, useState } from "react";

export type Loaded<T> = { phase: "loading" } | { phase: "error"; error: unknown } | { phase: "ready"; data: T };

/** Sayfa açılınca veriyi okur; `retry` yeniden dener. `load` bileşen dışında ya da useCallback ile sabit olmalı. */
export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<Loaded<T>>({ phase: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((data) => !controller.signal.aborted && setState({ phase: "ready", data }))
      .catch((error) => !controller.signal.aborted && setState({ phase: "error", error }));
    return () => controller.abort();
  }, [load, attempt]);

  const retry = useCallback(() => {
    setState({ phase: "loading" });
    setAttempt((n) => n + 1);
  }, []);
  return { state, retry };
}
