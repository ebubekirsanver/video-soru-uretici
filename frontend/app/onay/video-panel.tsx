"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type { SetQuestion } from "@/lib/api";
import ui from "@/components/ui.module.css";
import VideoBox from "@/components/video-box";
import { useYouTubePlayer } from "@/components/youtube-player";
import { formatTimestamp } from "@/lib/format";
import { STATUS_TEXT } from "@/lib/review";
import { placeMarks, timelineDuration } from "@/lib/timeline";
import styles from "./onay.module.css";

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
  const player = useYouTubePlayer(videoId, seconds);
  const { status, playing, hold, playFrom, togglePlay } = player;
  const [listOpen, setListOpen] = useState(false); // yalnızca telefonda: kaynaklar kapalı başlar
  const listButtonRef = useRef<HTMLButtonElement>(null);
  const picked = useRef<number | null>(null); // işaret ya da satırla seçilen soru

  // Önceki / Sonraki ve karar sonrası geçişte video oynamaz; zamana basıldıysa pick zaten oynatmıştır
  useEffect(() => {
    const byTime = picked.current === selected;
    picked.current = null;
    if (!byTime) hold(seconds);
  }, [selected, seconds, hold]);

  const pick = (index: number) => {
    const at = questions[index].source_start_seconds;
    if (at !== null) playFrom(at);
    if (index !== selected) {
      if (at !== null) picked.current = index;
      onSelect(index);
    }
    if (listOpen) {
      // Liste kapanınca basılan satır kaybolur; odak listenin düğmesinde kalır
      setListOpen(false);
      listButtonRef.current?.focus();
    }
  };

  return (
    <>
      <div className={styles.screen}>
        <VideoBox player={player} videoId={videoId} seconds={seconds} note="Soruları onaylamaya devam edebilirsiniz." />
      </div>

      {/* Tasarımdan bilinçli fark: alıntı oynatıcının üstünde değil altında (YouTube üstünün kapatılmasına izin vermiyor) */}
      {seconds !== null ? (
        <p className={ui.quote}>
          <span className={ui.highlight}>{question.source_quote}</span>
        </p>
      ) : (
        <p className={ui.noTime}>Bu alıntı transkriptte birebir bulunamadı. Video belirli bir ana gidemiyor.</p>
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
        <button
          ref={listButtonRef}
          type="button"
          className={styles.sourcesToggle}
          aria-expanded={listOpen}
          onClick={() => setListOpen(!listOpen)}
        >
          Transkriptteki kaynaklar
          <span aria-hidden="true">{listOpen ? "−" : "+"}</span>
        </button>
        <div className={styles.sourceList} data-open={listOpen || undefined}>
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
        </div>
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
      {/* Telefonda düğmelerin yerini alan gösterge; aynı bilgi kaynak listesinde olduğu için okunmaz */}
      <div className={styles.dots} aria-hidden="true">
        {questions.map((q, i) => {
          const place = places[i];
          return (
            place && (
              <span
                key={q.question_id}
                style={{ left: `${place.percent}%` }}
                data-status={q.status}
                data-selected={i === selected || undefined}
              />
            )
          );
        })}
      </div>
    </div>
  );
}
