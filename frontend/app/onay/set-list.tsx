"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { describeError, getSets, type SetSummary } from "@/lib/api";
import ErrorBox from "./error-box";
import styles from "./onay.module.css";

type State = { phase: "loading" } | { phase: "error"; error: unknown } | { phase: "ready"; sets: SetSummary[] };

const DATE = new Intl.DateTimeFormat("tr-TR", { dateStyle: "long", timeStyle: "short" });

export default function SetList() {
  const [state, setState] = useState<State>({ phase: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getSets(controller.signal)
      .then((sets) => setState({ phase: "ready", sets }))
      .catch((error) => {
        if (!controller.signal.aborted) setState({ phase: "error", error });
      });
    return () => controller.abort();
  }, [attempt]);

  if (state.phase === "loading") return <p role="status">Setler yükleniyor...</p>;
  if (state.phase === "error") {
    const retry = () => {
      setState({ phase: "loading" });
      setAttempt((n) => n + 1);
    };
    return <ErrorBox {...describeError(state.error)} onRetry={retry} />;
  }
  if (state.sets.length === 0) {
    return (
      <p>
        Henüz soru seti yok. <Link href="/">Videolar</Link> sayfasında Konu + Bloom biçimiyle soru üretince burada görünür.
      </p>
    );
  }
  return (
    <ul className={styles.setList}>
      {state.sets.map((s) => (
        <li key={s.set_id}>
          <Link href={`/onay/${s.set_id}`} className={styles.setLink}>
            <span className={styles.setName}>Video {s.video_id}</span>
            <span className={styles.setMeta}>
              {DATE.format(new Date(s.created_at))}, {s.context_mode === "rag" ? "RAG" : "tam transkript"}
            </span>
            <span className={styles.setCounts}>
              {s.question_count} soru: {s.pending_count} bekliyor, {s.approved_count} onaylı, {s.rejected_count} ret
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
