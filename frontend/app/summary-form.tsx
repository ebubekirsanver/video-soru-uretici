"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { createVideo, describeError } from "@/lib/api";
import { validateYouTubeUrl } from "@/lib/youtube";
import styles from "./home.module.css";

/** Özeti ister ve video sayfasına gider. Kayıtlı özet yeniden üretilmez, hemen açılır. */
export default function SummaryForm() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const problem = validateYouTubeUrl(url);
    setFieldError(problem);
    setError(null);
    if (problem) {
      inputRef.current?.focus();
      return; // geçersiz bağlantıyla istek gönderilmez
    }

    const controller = new AbortController();
    controllerRef.current = controller;
    setBusy(true);
    try {
      const video = await createVideo(url.trim(), controller.signal);
      router.push(`/video/${video.video_id}`); // düğme, yeni sayfa açılana kadar kilitli kalır
    } catch (err) {
      if (controller.signal.aborted) return;
      setError(err);
      setBusy(false);
    }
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
        {busy && "Altyazıdan bilgiler çıkarılıyor, bölümler yazılıyor ve altyazıyla karşılaştırılıyor. Birkaç dakika, uzun videolarda daha çok sürebilir."}
      </p>
      {error !== null && (
        <div className={styles.formError}>
          <ErrorBox {...describeError(error)} />
        </div>
      )}
    </form>
  );
}
