"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import AppHeader from "@/components/app-header";
import ErrorBox from "@/components/error-box";
import SetItems from "@/components/set-items";
import ui from "@/components/ui.module.css";
import { useLoad } from "@/components/use-load";
import VideoBox from "@/components/video-box";
import { useYouTubePlayer } from "@/components/youtube-player";
import { createVideo, describeError, getVideo, type VideoResponse } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import { videoTitle } from "@/lib/videos";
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
  // Basılan konunun anı; oynatıcı açılamazsa YouTube bağlantısı bu anı kullanır
  const [seconds, setSeconds] = useState<number | null>(null);
  const player = useYouTubePlayer(video.video_id);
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
          <h1>{videoTitle(video)}</h1>
        </div>

        {video.summary === null ? (
          <MissingSummary videoId={video.video_id} onReady={setVideo} />
        ) : (
          <>
            <div className={styles.summary}>
              {paragraphs.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
            </div>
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
                          aria-label={`Videoyu ${time} anından oynat: ${topic.title}`}
                          onClick={() => {
                            setSeconds(topic.start_seconds);
                            player.playFrom(topic.start_seconds);
                          }}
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

        {video.sets.length > 0 && (
          <div>
            <h2>Önceki soru setleri</h2>
            <SetItems sets={video.sets} showTitle={false} />
          </div>
        )}
      </main>
    </div>
  );
}

/** Video kaydından önce soru üretilmiş videolarda özet yoktur; istenirse burada çıkarılır. */
function MissingSummary({ videoId, onReady }: { videoId: string; onReady: (video: VideoResponse) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      onReady(await createVideo(`https://www.youtube.com/watch?v=${videoId}`));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <div className={styles.missing}>
      <p>Bu videonun özeti henüz çıkarılmadı.</p>
      <button type="button" className={ui.smallButton} disabled={busy} onClick={create}>
        {busy ? "Özetleniyor..." : "Özet çıkar"}
      </button>
      <p role="status">{busy && "Altyazı okunuyor ve özet yazılıyor. Uzun videolarda birkaç dakika sürebilir."}</p>
      {error !== null && <ErrorBox {...describeError(error)} />}
    </div>
  );
}
