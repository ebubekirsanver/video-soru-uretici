"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { ApiError, createSet, describeError, type ContextMode } from "@/lib/api";
import styles from "./video.module.css";

// Backend Bloom düzeylerini kendisi eşlesin diye 6 konu (düzey başına bir soru)
const TOPIC_COUNT = 6;

const MODES: { value: ContextMode; title: string; help: string }[] = [
  {
    value: "rag",
    title: "Konulara göre, ilgili bölümlerden",
    help: "Her soru için transkriptin yalnızca ilgili bölümleri kullanılır (RAG).",
  },
  {
    value: "full",
    title: "Konulara göre, bütün videodan",
    help: "Her soru için transkriptin tamamı kullanılır.",
  },
];

export default function GenerateForm({ videoId }: { videoId: string }) {
  const router = useRouter();
  const [mode, setMode] = useState<ContextMode>("rag");
  const [checkSupport, setCheckSupport] = useState(false); // ek ücretli çağrı yaptığı için varsayılan kapalı
  const [busy, setBusy] = useState(false);
  const [empty, setEmpty] = useState(false); // model hiç soru üretmedi
  const [error, setError] = useState<unknown>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  async function generate() {
    if (busy) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setBusy(true);
    setEmpty(false);
    setError(null);
    try {
      const result = await createSet(
        {
          url: `https://www.youtube.com/watch?v=${videoId}`,
          context_mode: mode,
          count: TOPIC_COUNT,
          ...(checkSupport ? { check_support: true } : {}),
        },
        controller.signal,
      );
      if (result.set_id) {
        router.push(`/onay/${result.set_id}`); // düğme, onay ekranı açılana kadar kilitli kalır
        return;
      }
      setEmpty(true);
    } catch (err) {
      if (controller.signal.aborted) return;
      setError(err);
    }
    setBusy(false);
  }

  // İstek zaman aşımına uğrasa da sunucu üretimi sürdürür ve seti saklar
  const timedOut = error instanceof ApiError && error.kind === "timeout";

  return (
    <>
      <fieldset className={styles.modes} disabled={busy}>
        <legend>Soruları üretin</legend>
        {MODES.map((m) => (
          <label key={m.value}>
            <input type="radio" name="mode" value={m.value} checked={mode === m.value} onChange={() => setMode(m.value)} />
            <span>
              <strong>{m.title}</strong>
              <span>{m.help}</span>
            </span>
          </label>
        ))}
        <label>
          <input type="checkbox" checked={checkSupport} onChange={(e) => setCheckSupport(e.target.checked)} />
          <span>
            <strong>Alıntı cevabı destekliyor mu, modele sor</strong>
            <span>Soru sayısı kadar ek ücretli model çağrısı yapar. Sonuç onay ekranında görünür.</span>
          </span>
        </label>
      </fieldset>
      <button type="button" className={ui.bigButton} disabled={busy} onClick={generate}>
        {busy ? "Sorular üretiliyor..." : `${TOPIC_COUNT} soru üret`}
      </button>
      <p role="status" className={styles.progress} hidden={!busy && !empty}>
        {busy &&
          "Konular seçiliyor, her konu için bir soru yazılıyor ve alıntılar transkriptte aranıyor. Birkaç dakika sürebilir. Bitince onay ekranı açılır."}
        {empty && "Model bu videodan kullanılabilir soru üretemedi. Yeniden deneyebilir ya da öteki üretim biçimini seçebilirsiniz."}
      </p>
      {error !== null && (
        <div className={styles.error}>
          {timedOut ? (
            <ErrorBox
              title="Sunucu zamanında yanıt vermedi."
              detail="Üretim sunucuda sürüyor olabilir. Yeniden üretmeden önce biraz bekleyip Onay sayfasına bakın."
            />
          ) : (
            <ErrorBox {...describeError(error)} />
          )}
          {timedOut && <Link href="/onay">Onay sayfasını aç</Link>}
        </div>
      )}
      <p className={styles.sideNote}>Sorular önce sizin onayınıza gelir. Öğrenciler yalnızca onayladıklarınızı görür.</p>
    </>
  );
}
