"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type { SetQuestion } from "@/lib/api";
import { formatTimestamp, youtubeTimeUrl } from "@/lib/format";
import { STATUS_TEXT } from "@/lib/review";
import { placeMarks, timelineDuration } from "@/lib/timeline";
import styles from "./onay.module.css";
import { useYouTubePlayer } from "./youtube-player";

interface Props {
  videoId: string;
  duration: number | null;
  questions: SetQuestion[];
  selected: number;
  locked: boolean; // karar kaydedilirken soru değiştirilemez
  onSelect: (index: number) => void;
}

/** Sol sütun: oynatıcı, altında alıntı, zaman çizgisi ve transkriptteki kaynaklar. */
export default function VideoPanel({ videoId, duration, questions, selected, locked, onSelect }: Props) {
  const question = questions[selected];
  const seconds = question.source_start_seconds;
  const { hostRef, status, playing, cue, togglePlay } = useYouTubePlayer(videoId, seconds);

  const pick = (index: number) => {
    // Seçili soruya yeniden basınca video o ana geri döner
    if (index === selected) cue(seconds);
    else onSelect(index);
  };

  return (
    <>
      <div className={styles.videoBox}>
        <div ref={hostRef} className={styles.player} hidden={status === "blocked" || status === "failed"} />
        {(status === "blocked" || status === "failed") && (
          <div className={styles.videoFallback} role="status">
            <p>
              {status === "blocked"
                ? "Bu video burada oynatılamıyor: sahibi başka sitelerde oynatmaya izin vermemiş ya da video kaldırılmış olabilir."
                : "Video oynatıcısı yüklenemedi."}{" "}
              Soruları onaylamaya devam edebilirsiniz.
            </p>
            <a href={youtubeTimeUrl(videoId, seconds ?? 0)} target="_blank" rel="noopener noreferrer">
              YouTube&apos;da aç{seconds !== null && ` (${formatTimestamp(seconds)})`}
            </a>
          </div>
        )}
      </div>

      {/* Tasarımdan bilinçli fark: alıntı oynatıcının üstünde değil altında (YouTube üstünün kapatılmasına izin vermiyor) */}
      {seconds !== null ? (
        <p className={styles.quote}>
          <span className={styles.highlight}>{question.source_quote}</span>
        </p>
      ) : (
        <p className={styles.noTime}>Bu alıntı transkriptte birebir bulunamadı. Video belirli bir ana gidemiyor.</p>
      )}

      <div className={styles.timelineRow}>
        <button
          type="button"
          className={styles.play}
          onClick={togglePlay}
          disabled={status !== "ready"}
          aria-label={playing ? "Videoyu duraklat" : "Videoyu oynat"}
        >
          <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
            <path d={playing ? "M5 3h4v14H5zM11 3h4v14h-4z" : "M6 3.5v13l11-6.5z"} fill="currentColor" />
          </svg>
        </button>
        <div className={styles.timelineColumn}>
          <Timeline duration={duration} questions={questions} selected={selected} locked={locked} onPick={pick} />
          <span className={styles.clock}>
            {seconds === null ? "Kaynak anı yok" : formatTimestamp(seconds)}
            {duration !== null && ` / ${formatTimestamp(duration)}`}
          </span>
        </div>
      </div>

      <section className={styles.sources} aria-labelledby="sources-title">
        <h2 id="sources-title">Transkriptteki kaynaklar</h2>
        {questions.map((q, i) => (
          <button
            key={q.question_id}
            type="button"
            className={styles.source}
            aria-current={i === selected ? "true" : undefined}
            aria-label={`Soru ${i + 1}, ${STATUS_TEXT[q.status]}: ${q.source_start_seconds === null ? "alıntı transkriptte bulunamadı" : `${formatTimestamp(q.source_start_seconds)}, ${q.source_quote}`}`}
            disabled={locked}
            onClick={() => pick(i)}
          >
            <span className={styles.sourceTime}>
              {q.source_start_seconds === null ? "yok" : formatTimestamp(q.source_start_seconds)}
            </span>
            <span className={styles.sourceText}>
              <span>{q.source_start_seconds === null ? `Soru ${i + 1}: alıntı transkriptte bulunamadı` : q.source_quote}</span>
            </span>
          </button>
        ))}
      </section>
    </>
  );
}

const SIGN = { approved: "✓", rejected: "✕" };

function Timeline({ duration, questions, selected, locked, onPick }: Omit<Props, "videoId" | "onSelect"> & { onPick: (index: number) => void }) {
  const trackRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);

  useEffect(() => {
    const track = trackRef.current;
    if (!track) return;
    const observer = new ResizeObserver(() => setWidth(track.clientWidth));
    observer.observe(track);
    return () => observer.disconnect();
  }, []);

  const times = questions.map((q) => q.source_start_seconds);
  const total = timelineDuration(duration, times);
  const places = useMemo(() => placeMarks(times, total, width), [times.join(), total, width]);
  const rows = Math.max(2, ...places.map((p) => (p ? p.row + 1 : 0)));

  return (
    <div ref={trackRef} className={styles.timeline} style={{ "--rows": rows } as CSSProperties}>
      <div className={styles.track} />
      <div className={styles.progress} style={{ width: `${places[selected]?.percent ?? 0}%` }} />
      {questions.map((q, i) => {
        const place = places[i];
        if (!place) return null; // kaynağı doğrulanamayan soru çizgide yer almaz
        return (
          <button
            key={q.question_id}
            type="button"
            className={styles.mark}
            style={{ left: `${place.percent}%`, "--row": place.row } as CSSProperties}
            data-status={q.status}
            aria-current={i === selected ? "true" : undefined}
            aria-label={`Soru ${i + 1}, ${formatTimestamp(q.source_start_seconds ?? 0)}, ${STATUS_TEXT[q.status]}`}
            disabled={locked}
            onClick={() => onPick(i)}
          >
            <span aria-hidden="true">{q.status === "pending" ? i + 1 : SIGN[q.status]}</span>
          </button>
        );
      })}
    </div>
  );
}
