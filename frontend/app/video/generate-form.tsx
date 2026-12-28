"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { QUEUED_TEXT, useJob } from "@/components/use-job";
import { describeError, type ContextMode } from "@/lib/api";
import { SHARE_MODE } from "@/lib/config";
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
  const [empty, setEmpty] = useState(false); // model hiç soru üretmedi
  const { phase, busy, error, start } = useJob(
    `sorular:${videoId}`,
    (job) => {
      if (!job.result_id) return setEmpty(true);
      router.push(`/onay/${job.result_id}`);
      return new Promise<void>(() => {}); // düğme, onay ekranı açılana kadar kilitli kalır
    },
    { videoId, kind: "questions" },
  );

  function generate() {
    if (busy) return;
    setEmpty(false);
    start({
      kind: "questions",
      url: `https://www.youtube.com/watch?v=${videoId}`,
      context_mode: mode,
      count: TOPIC_COUNT,
      ...(checkSupport ? { check_support: true } : {}),
    });
  }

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
        {/* Ek ücretli çağrı: paylaşım modunda sunucu da reddeder */}
        {!SHARE_MODE && (
          <label>
            <input type="checkbox" checked={checkSupport} onChange={(e) => setCheckSupport(e.target.checked)} />
            <span>
              <strong>Alıntı cevabı destekliyor mu, modele sor</strong>
              <span>Soru sayısı kadar ek ücretli model çağrısı yapar. Sonuç onay ekranında görünür.</span>
            </span>
          </label>
        )}
      </fieldset>
      <button type="button" className={ui.bigButton} disabled={busy} onClick={generate}>
        {busy ? "Sorular üretiliyor..." : `${TOPIC_COUNT} soru üret`}
      </button>
      <p role="status" className={styles.progress} hidden={!busy && !empty}>
        {phase === "queued" && QUEUED_TEXT}
        {phase === "running" &&
          "Konular seçiliyor, her konu için bir soru yazılıyor ve alıntılar transkriptte aranıyor. Birkaç dakika sürebilir. Bitince onay ekranı açılır."}
        {empty && "Model bu videodan kullanılabilir soru üretemedi. Yeniden deneyebilir ya da öteki üretim biçimini seçebilirsiniz."}
      </p>
      {error !== null && !busy && (
        <div className={styles.error}>
          <ErrorBox {...describeError(error)} />
        </div>
      )}
      <p className={styles.sideNote}>Sorular önce sizin onayınıza gelir. Öğrenciler yalnızca onayladıklarınızı görür.</p>
    </>
  );
}
