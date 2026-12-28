"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, createJob, getActiveJobs, getJob, jobError, type Job, type JobRequest } from "@/lib/api";
import { followJob } from "@/lib/jobs";

export type JobPhase = "idle" | "queued" | "running";

// Sekmenin belleği: sayfa yenilense de iş kimliği kaybolmaz. Kapalıysa (gizli pencere ayarı) yalnızca yenileme etkilenir
const storage = {
  get(key: string) {
    try {
      return sessionStorage.getItem(key);
    } catch {
      return null;
    }
  },
  set(key: string, value: string | null) {
    try {
      if (value === null) sessionStorage.removeItem(key);
      else sessionStorage.setItem(key, value);
    } catch {}
  },
};

/** Arka plan işini başlatır ve bitene kadar izler; sayfa yenilenince süren işi yeniden bulur.
 *
 *  `name`: sekme belleğindeki ad (ekran başına farklı). `find` verilirse sekme işi bilmese de sunucudaki süren iş aranır
 *  (ör. başka cihazdan açılan video sayfası). `onDone` iş başarıyla bitince bir kez çağrılır; o bitene kadar meşgul görünür. */
export function useJob(name: string, onDone: (job: Job) => void | Promise<void>, find?: { videoId: string; kind: Job["kind"] }) {
  const [phase, setPhase] = useState<JobPhase>("idle");
  const [error, setError] = useState<unknown>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const doneRef = useRef(onDone);
  useEffect(() => {
    doneRef.current = onDone;
  });
  const key = `is:${name}`;
  const videoId = find?.videoId;
  const kind = find?.kind;

  /** Yeni bir izleme açar; önceki izleme (varsa) durur. */
  const follow = useCallback(
    async (source: (signal: AbortSignal) => Promise<string | null>) => {
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      const { signal } = controller;
      try {
        const jobId = await source(signal);
        signal.throwIfAborted();
        if (jobId === null) return setPhase("idle");
        storage.set(key, jobId);
        const result = await followJob(jobId, getJob, (job) => setPhase(job.status === "queued" ? "queued" : "running"), signal);
        storage.set(key, null);
        if (result === "lost") throw new ApiError("job_lost", null, null);
        if (result.error) throw jobError(result.error);
        await doneRef.current(result);
        if (!signal.aborted) setPhase("idle");
      } catch (err) {
        if (signal.aborted) return;
        setError(err);
        setPhase("idle");
      }
    },
    [key],
  );

  useEffect(() => {
    const known = storage.get(key);
    if (known) {
      setPhase("running");
      follow(async () => known);
    } else if (videoId) {
      // Arama başarısız olursa sayfa bozulmaz; aynı iş yeniden istenirse sunucu süren işi döndürür
      follow(async (signal) => (await getActiveJobs(videoId, signal).catch(() => [])).find((job) => job.kind === kind)?.job_id ?? null);
    }
    return () => controllerRef.current?.abort();
  }, [follow, key, videoId, kind]);

  const start = useCallback(
    (request: JobRequest) => {
      setError(null);
      setPhase("running");
      return follow(async (signal) => (await createJob(request, signal)).job_id);
    },
    [follow],
  );

  return { phase, busy: phase !== "idle", error, start };
}

export const QUEUED_TEXT = "Sırada bekliyor; önce başka bir iş bitecek.";
