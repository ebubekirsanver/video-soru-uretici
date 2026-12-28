"use client";

import Link from "next/link";
import ErrorBox from "@/components/error-box";
import { useLoad } from "@/components/use-load";
import { describeError, getVideos } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import { videoStatus, videoTitle } from "@/lib/videos";
import styles from "./home.module.css";

/** Kayıtlı videolar. Sunucuya ulaşılamazsa hata burada görünür; ayrı bir sağlık göstergesi yoktur. */
export default function VideoList() {
  const { state, retry } = useLoad(getVideos);
  if (state.phase === "loading") return <p role="status">Videolar yükleniyor...</p>;
  if (state.phase === "error") return <ErrorBox {...describeError(state.error)} onRetry={retry} />;
  if (state.data.length === 0) return <p>Henüz video yok. İlk videonuzun bağlantısını yukarıya yapıştırın.</p>;
  return (
    <ul className={styles.list}>
      {state.data.map((video) => {
        const status = videoStatus(video);
        const title = videoTitle(video);
        return (
          <li key={video.video_id}>
            <div className={styles.listTitle}>
              <h3>
                <Link href={`/video/${video.video_id}`}>{title}</Link>
              </h3>
              {video.duration_seconds !== null && <p>{formatTimestamp(video.duration_seconds)}</p>}
            </div>
            <p className={styles.listStatus}>{status.text}</p>
            <Link href={status.href} aria-label={`${status.action}: ${title}`}>
              {status.action}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
