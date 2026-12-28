"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { QUEUED_TEXT, useJob } from "@/components/use-job";
import { describeError } from "@/lib/api";
import { validateYouTubeUrl } from "@/lib/youtube";
import styles from "./home.module.css";

/** Özeti ister ve video sayfasına gider. Kayıtlı özet yeniden üretilmez, hemen açılır. */
export default function SummaryForm() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Yeni sayfa açılana kadar düğme kilitli kalsın diye bitmeyen söz döner
  const { phase, busy, error, start } = useJob("ana-sayfa", (job) => {
    router.push(`/video/${job.video_id}`);
    return new Promise(() => {});
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const problem = validateYouTubeUrl(url);
    setFieldError(problem);
    if (problem) {
      inputRef.current?.focus();
      return; // geçersiz bağlantıyla istek gönderilmez
    }
    start({ kind: "summary", url: url.trim() });
  }

  return (
    <form className={styles.form} onSubmit={submit} noValidate>
      <label>
        YouTube bağlantısı
        <input
          ref={inputRef}
          type="url"
          inputMode="url"
          autoComplete="off"
          placeholder="https://www.youtube.com/watch?v=..."
          value={url}
          readOnly={busy}
          onChange={(e) => {
            setUrl(e.target.value);
            setFieldError(null);
          }}
          aria-invalid={fieldError ? true : undefined}
          aria-describedby={fieldError ? "url-error" : undefined}
        />
      </label>
      <button type="submit" className={ui.bigButton} disabled={busy}>
        {busy ? "Özetleniyor..." : "Özetle"}
      </button>
      {fieldError && (
        <p id="url-error" role="alert" className={styles.formNote}>
          {fieldError}
        </p>
      )}
      <p role="status" className={styles.formNote} hidden={!busy}>
        {phase === "queued" && QUEUED_TEXT}
        {phase === "running" && "Özet, altyazının tamamından tek seferde yazılıyor. Birkaç dakika sürebilir."}
      </p>
      {error !== null && !busy && (
        <div className={styles.formError}>
          <ErrorBox {...describeError(error)} />
        </div>
      )}
    </form>
  );
}
