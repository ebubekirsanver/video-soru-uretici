"use client";

import Link from "next/link";
import { useCallback, useRef, useState } from "react";
import AppHeader from "@/components/app-header";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { useLoad } from "@/components/use-load";
import VideoBox from "@/components/video-box";
import { useYouTubePlayer } from "@/components/youtube-player";
import { ApiError, createDetailedSummary, describeError, getVideo, type VideoResponse } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import { videoTitle } from "@/lib/videos";
import DetailedSummary from "./detailed-summary";
import GenerateForm from "./generate-form";
import styles from "./video.module.css";

export default function VideoScreen({ videoId }: { videoId: string }) {
  const load = useCallback((signal: AbortSignal) => getVideo(videoId, signal), [videoId]);
  const { state, retry } = useLoad(load);

  if (state.phase === "ready") return <Video initial={state.data} />;
  return (
    <>
      <div className={ui.topBar}>
        <AppHeader current="videos" />
      </div>
      <main className={ui.plainMain}>
        <h1 className={ui.pageTitle}>Özet ve soru üretimi</h1>
        {state.phase === "loading" ? (
          <p role="status">Video yükleniyor...</p>
        ) : (
          <>
            <ErrorBox {...describeError(state.error)} onRetry={retry} />
            <p>
              <Link href="/">Videolara dön</Link>
            </p>
          </>
        )}
      </main>
    </>
  );
}

function Video({ initial }: { initial: VideoResponse }) {
  const [video, setVideo] = useState(initial);
  // Basılan zaman; oynatıcı açılamazsa YouTube bağlantısı bu anı kullanır
  const [seconds, setSeconds] = useState<number | null>(null);
  const player = useYouTubePlayer(video.video_id);
  const headingRef = useRef<HTMLHeadingElement>(null);

  function play(at: number) {
    setSeconds(at);
    player.playFrom(at);
  }

  function showNew(next: VideoResponse) {
    setVideo(next);
    headingRef.current?.focus(); // basılan düğme ekrandan kalkıyor; odak sayfanın başına geçer
  }

  // Model özeti 1-2 paragraf yazar; boş satırlardan bölünür
  const paragraphs = (video.summary ?? "").split(/\n\s*\n/).filter((p) => p.trim());

  return (
    <div className={styles.page}>
      <section aria-label="Video ve soru üretimi" className={styles.side}>
        <AppHeader current="videos" />
        <VideoBox player={player} videoId={video.video_id} seconds={seconds} />
        <GenerateForm videoId={video.video_id} />
      </section>

      <main className={styles.main}>
        <div>
          {video.duration_seconds !== null && <p className={styles.duration}>{formatTimestamp(video.duration_seconds)}</p>}
          <h1 ref={headingRef} tabIndex={-1}>
            {videoTitle(video)}
          </h1>
        </div>

        {video.detailed_summary ? (
          <>
            <DetailedSummary data={video.detailed_summary} onPlay={play} />
            <CreateSummary videoId={video.video_id} label="Özeti yeniden çıkar" regenerate onReady={showNew} />
          </>
        ) : video.summary === null ? (
          <div className={styles.create}>
            <p>Bu videonun özeti henüz çıkarılmadı.</p>
            <CreateSummary videoId={video.video_id} label="Özet çıkar" onReady={showNew} />
          </div>
        ) : (
          <>
            <div className={styles.summary}>
              {paragraphs.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
            </div>
            <CreateSummary videoId={video.video_id} label="Ayrıntılı özet çıkar" onReady={showNew} />
            <div>
              <h2>Konular</h2>
              {video.topics.length === 0 ? (
                <p className={styles.note}>Konu başlığı bulunamadı.</p>
              ) : (
                <ol className={styles.topics}>
                  {video.topics.map((topic, i) => {
                    const time = formatTimestamp(topic.start_seconds);
                    return (
                      <li key={i}>
                        <button
                          type="button"
                          className={styles.time}
                          aria-label={`Videoyu ${time} anından oynat: ${topic.title}`}
                          onClick={() => play(topic.start_seconds)}
                        >
                          {time}
                        </button>
                        <h3>
                          {topic.title}
                          {!topic.start_verified && <span> (doğrulanamadı)</span>}
                        </h3>
                      </li>
                    );
                  })}
                </ol>
              )}
              <p className={styles.note}>Konu zamanlarını model verir; yaklaşıktır.</p>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

interface CreateProps {
  videoId: string;
  label: string;
  regenerate?: boolean; // kayıtlı ayrıntılı özetin yerine yenisi; önce onay istenir
  onReady: (video: VideoResponse) => void;
}

/** Ayrıntılı özeti istenince üretir. Üretim sürerken ve başarısız olursa sayfadaki eski özet yerinde kalır. */
function CreateSummary({ videoId, label, regenerate = false, onReady }: CreateProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  async function create() {
    if (busy) return;
    setConfirming(false);
    setBusy(true);
    setError(null);
    try {
      onReady(await createDetailedSummary(videoId, regenerate));
    } catch (err) {
      setError(err);
    }
    setBusy(false);
  }

  // İstek zaman aşımına uğrasa da sunucu üretimi sürdürür ve özeti saklar
  const timedOut = error instanceof ApiError && error.kind === "timeout";

  return (
    <div className={styles.create}>
      <div className={styles.createRow}>
        <button
          ref={buttonRef}
          type="button"
          className={ui.smallButton}
          disabled={busy}
          aria-expanded={regenerate ? confirming : undefined}
          onClick={() => (regenerate ? setConfirming(!confirming) : create())}
        >
          {busy ? "Özet yazılıyor..." : label}
        </button>
        {!regenerate && <span>Birkaç ücretli model çağrısı yapar.</span>}
      </div>
      {confirming && (
        <div role="group" aria-labelledby="confirm-text" className={styles.confirm}>
          <p id="confirm-text">Yeni özet eskisinin yerine geçer ve ücretli model çağrısı yapar.</p>
          <div className={styles.confirmButtons}>
            <button type="button" className={ui.smallButton} onClick={create}>
              Yeniden çıkar
            </button>
            <button
              type="button"
              className={ui.smallButton}
              onClick={() => {
                setConfirming(false);
                buttonRef.current?.focus(); // basılan düğme kayboluyor
              }}
            >
              Vazgeç
            </button>
          </div>
        </div>
      )}
      <p role="status">
        {busy &&
          `Altyazıdan bilgiler çıkarılıyor, bölümler yazılıyor ve altyazıyla karşılaştırılıyor. Birkaç dakika, uzun videolarda daha çok sürebilir.${regenerate ? " Bitene kadar eski özet burada kalır." : ""}`}
      </p>
      {timedOut ? (
        <ErrorBox
          title="Sunucu zamanında yanıt vermedi."
          detail="Üretim sunucuda sürüyor olabilir. Yeniden çıkarmadan önce biraz bekleyip sayfayı yenileyin."
        />
      ) : (
        error !== null && <ErrorBox {...describeError(error)} />
      )}
    </div>
  );
}
