"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import AppHeader from "@/components/app-header";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { useLoad } from "@/components/use-load";
import {
  ApiError,
  describeError,
  getSet,
  sendDecision,
  type DecisionRequest,
  type DecisionStatus,
  type SetQuestion,
  type SetResponse,
} from "@/lib/api";
import { missingQuestionsNote, topicTitle } from "@/lib/format";
import { nextPending, NOTE_MAX_LENGTH, REJECT_REASONS, reasonLabel, reviewSummary, STATUS_TEXT, SUPPORT_TEXT } from "@/lib/review";
import styles from "./onay.module.css";
import PracticeLink from "./practice-link";
import VideoPanel from "./video-panel";

/** Seti sunucudan okur; kararlar sunucuda durduğu için sayfa yenilenince kaybolmaz. */
export default function ReviewScreen({ setId }: { setId: string }) {
  const load = useCallback((signal: AbortSignal) => getSet(setId, signal), [setId]);
  const { state, retry } = useLoad(load);

  if (state.phase === "ready") return <Review setId={setId} initial={state.data} />;
  return (
    <>
      <div className={ui.topBar}>
        <AppHeader current="review" />
      </div>
      <main className={ui.plainMain}>
        <h1 className={ui.pageTitle}>Öğretmen onayı</h1>
        {state.phase === "loading" ? (
          <p role="status">Sorular yükleniyor...</p>
        ) : (
          <>
            <ErrorBox {...describeError(state.error)} onRetry={retry} />
            <p>
              <Link href="/onay">Soru setlerine dön</Link>
            </p>
          </>
        )}
      </main>
    </>
  );
}

function describeDecisionError(err: unknown): { title: string; detail: string | null } {
  if (err instanceof ApiError && err.kind === "timeout") {
    return { title: "Sunucu yanıt vermedi.", detail: "Kararın kaydedilip kaydedilmediği bilinmiyor. Sayfayı yenileyip durumu kontrol edin." };
  }
  const { title, detail } = describeError(err);
  return { title: "Karar kaydedilemedi.", detail: detail ? `${title} ${detail}` : title };
}

const LETTERS = "ABCD";

function Review({ setId, initial }: { setId: string; initial: SetResponse }) {
  const [questions, setQuestions] = useState<SetQuestion[]>(initial.questions);
  const [selected, setSelected] = useState(0);
  const [rejecting, setRejecting] = useState(false);
  const [reasons, setReasons] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; detail: string | null } | null>(null);
  const [announcement, setAnnouncement] = useState(""); // ekran okuyucu için
  const busyRef = useRef(false); // çift tıklama, düğme kilitlenmeden ikinci istek göndermesin
  const headingRef = useRef<HTMLHeadingElement>(null);
  const rejectTitleRef = useRef<HTMLLegendElement>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const rejectButtonRef = useRef<HTMLButtonElement>(null);
  // Düğme ekrandan kalkınca odak kaybolmasın: yeni görünüm çizildikten sonra taşınır
  const [focusTarget, setFocusTarget] = useState<{ on: "heading" | "form" | "reject" | "error" } | null>(null);

  useEffect(() => {
    if (!focusTarget) return;
    ({ heading: headingRef, form: rejectTitleRef, reject: rejectButtonRef, error: errorRef })[focusTarget.on].current?.focus();
  }, [focusTarget]);

  const question = questions[selected];
  const statuses = questions.map((q) => q.status);
  const summary = reviewSummary(statuses);
  const waiting = question.status === "pending";
  const missing = missingQuestionsNote(initial.requested_count, initial.returned_count);
  const position = `Soru ${selected + 1} / ${questions.length}`;

  function closeForm() {
    setRejecting(false);
    setReasons([]);
    setNote("");
    setError(null);
  }

  function go(index: number) {
    if (busyRef.current) return;
    closeForm();
    setSelected((index + questions.length) % questions.length);
  }

  /** Karar önce sunucuya yazılır; ekrandaki durum yalnızca başarılı yanıttan sonra değişir. */
  async function decide(body: DecisionRequest) {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const { question_id, ...state } = await sendDecision(setId, question.question_id, body);
      const updated = questions.map((q) => (q.question_id === question_id ? { ...q, ...state } : q));
      const newStatuses: DecisionStatus[] = updated.map((q) => q.status);
      const next = body.decision === "pending" ? selected : nextPending(newStatuses, selected);
      setQuestions(updated);
      closeForm();
      setSelected(next);
      setAnnouncement(
        `Soru ${selected + 1} ${STATUS_TEXT[state.status]}. ${next === selected ? reviewSummary(newStatuses) : `Soru ${next + 1} gösteriliyor`}.`,
      );
      setFocusTarget({ on: "heading" });
    } catch (err) {
      setError(describeDecisionError(err));
      setFocusTarget({ on: "error" });
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  const length = question.question.length;
  const showForm = waiting && rejecting;

  return (
    <div className={styles.review} data-rejecting={showForm || undefined}>
      <section aria-label="Video ve transkript" className={styles.videoSide}>
        <AppHeader current="review" />
        <div className={styles.phoneStatus}>
          <strong>{position}</strong>
          <span>{summary}</span>
        </div>
        <VideoPanel
          videoId={initial.video_id}
          duration={initial.duration_seconds}
          questions={questions}
          selected={selected}
          locked={busy}
          onSelect={go}
        />
      </section>

      <main className={styles.reviewMain}>
        <div className={styles.statusRow}>
          <strong>{position}</strong>
          <span>{summary}</span>
        </div>
        <p role="status" className={ui.srOnly}>
          {announcement}
        </p>

        <div className={styles.reading}>
          <div className={styles.questionHead}>
            <h1 ref={headingRef} tabIndex={-1} data-size={length > 130 ? "small" : length > 60 ? "medium" : "large"}>
              {question.question}
            </h1>
            <p>
              {question.topic && `${topicTitle(question.topic)} konusundan, `}hedef düzey {question.bloom_level}
            </p>
          </div>

          <ol className={styles.options}>
            {question.options.map((option, i) => (
              <li key={i} data-correct={i === question.correct_index || undefined}>
                <span className={styles.letter}>{LETTERS[i]}</span>
                <span className={styles.optionText}>{option}</span>
                {i === question.correct_index && <span className={styles.correctNote}>Doğru cevap</span>}
              </li>
            ))}
          </ol>

          {question.source_start_seconds === null && (
            <div className={styles.block}>
              <h2 className={styles.warning}>Modelin verdiği alıntı transkriptte yok</h2>
              <p>{question.source_quote}</p>
            </div>
          )}
          {question.support && <p className={styles.support}>{SUPPORT_TEXT[question.support.label] ?? question.support.label}</p>}
          {question.explanation && (
            <div className={styles.block}>
              <h2>Açıklama</h2>
              <p>{question.explanation}</p>
            </div>
          )}
        </div>

        <div className={styles.decision}>
          {showForm && (
            <div className={styles.rejectForm}>
              <fieldset disabled={busy}>
                <legend ref={rejectTitleRef} tabIndex={-1}>
                  Neden reddediyorsunuz?
                </legend>
                <div className={styles.reasons}>
                  {REJECT_REASONS.map((r) => (
                    <label key={r.code}>
                      <input
                        type="checkbox"
                        checked={reasons.includes(r.code)}
                        onChange={(e) =>
                          setReasons((old) => (e.target.checked ? [...old, r.code] : old.filter((code) => code !== r.code)))
                        }
                      />
                      {r.label}
                    </label>
                  ))}
                </div>
              </fieldset>
              <label className={styles.note}>
                Not (isteğe bağlı)
                <textarea rows={2} maxLength={NOTE_MAX_LENGTH} value={note} disabled={busy} onChange={(e) => setNote(e.target.value)} />
              </label>
            </div>
          )}

          <div className={styles.actions}>
            {error && (
              <div ref={errorRef} tabIndex={-1}>
                <ErrorBox {...error} />
              </div>
            )}
            {showForm ? (
              <div className={styles.buttonPair}>
                <button
                  type="button"
                  className={styles.outline}
                  disabled={busy}
                  onClick={() => {
                    closeForm();
                    setFocusTarget({ on: "reject" });
                  }}
                >
                  Vazgeç
                </button>
                <button
                  type="button"
                  className={styles.danger}
                  disabled={busy || reasons.length === 0}
                  onClick={() => decide({ decision: "rejected", reasons, ...(note.trim() ? { note: note.trim() } : {}) })}
                >
                  {busy ? "Kaydediliyor..." : "Soruyu reddet"}
                </button>
              </div>
            ) : waiting ? (
              <div className={styles.buttonPair}>
                <button
                  ref={rejectButtonRef}
                  type="button"
                  className={styles.outline}
                  disabled={busy}
                  onClick={() => {
                    setError(null);
                    setRejecting(true);
                    setFocusTarget({ on: "form" });
                  }}
                >
                  Reddet
                </button>
                <button type="button" className={styles.approve} disabled={busy} onClick={() => decide({ decision: "approved" })}>
                  {busy ? "Kaydediliyor..." : "Onayla"}
                </button>
              </div>
            ) : (
              <div className={styles.decided} data-status={question.status}>
                <div>
                  <p className={styles.decidedTitle}>
                    <span aria-hidden="true">{question.status === "approved" ? "✓ " : "✕ "}</span>
                    {question.status === "approved" ? "Onaylandı" : "Reddedildi"}
                  </p>
                  <p>
                    {question.status === "approved"
                      ? "Öğrenci alıştırmasında kullanılabilir."
                      : question.reasons.map(reasonLabel).join(", ")}
                  </p>
                  {question.note && <p>Not: {question.note}</p>}
                </div>
                <button type="button" className={ui.smallButton} disabled={busy} onClick={() => decide({ decision: "pending" })}>
                  {busy ? "Kaydediliyor..." : "Kararı geri al"}
                </button>
              </div>
            )}
          </div>

          <nav aria-label="Sorular" className={styles.pager}>
            <button type="button" disabled={busy} onClick={() => go(selected - 1)}>
              Önceki soru
            </button>
            <button type="button" disabled={busy} onClick={() => go(selected + 1)}>
              Sonraki soru
            </button>
          </nav>

          {missing && <p className={styles.missing}>{missing}</p>}
          <PracticeLink
            setId={setId}
            initialToken={initial.practice_token}
            approved={statuses.filter((s) => s === "approved").length}
            pending={statuses.filter((s) => s === "pending").length}
          />
        </div>
      </main>
    </div>
  );
}
