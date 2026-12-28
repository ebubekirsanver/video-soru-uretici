// Arka plan işini bitene kadar izler. İstek kodu dışarıdan verilir ki sunucusuz denenebilsin (jobs.test.mjs).
import type { Job } from "./api";

export const POLL_MS = 2500;
const MAX_FAILURES = 5; // art arda bu kadar geçici hatadan sonra vazgeçilir

/** "lost": sunucu işi tanımıyor; büyük olasılıkla yeniden başladı ve iş yarıda kaldı. */
export type JobResult = Job | "lost";

const TEMPORARY = ["network", "timeout", "server"];

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    const stop = () => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stop);
      resolve();
    }, ms);
    signal.addEventListener("abort", stop, { once: true });
  });
}

export async function followJob(
  jobId: string,
  getJob: (id: string, signal: AbortSignal) => Promise<Job>,
  onUpdate: (job: Job) => void,
  signal: AbortSignal,
  pollMs = POLL_MS,
): Promise<JobResult> {
  let failures = 0;
  for (;;) {
    try {
      const job = await getJob(jobId, signal);
      failures = 0;
      signal.throwIfAborted();
      onUpdate(job);
      if (job.status === "done" || job.status === "failed") return job;
    } catch (err) {
      if (signal.aborted) throw err;
      const kind = (err as { kind?: string }).kind ?? "";
      if (kind === "not_found") return "lost";
      failures += 1;
      if (!TEMPORARY.includes(kind) || failures > MAX_FAILURES) throw err;
    }
    await wait(pollMs, signal);
  }
}
