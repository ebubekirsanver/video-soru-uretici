"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { useLoad } from "@/components/use-load";
import VideoBox from "@/components/video-box";
import { useYouTubePlayer } from "@/components/youtube-player";
import { ApiError, getPractice, type PracticeResponse } from "@/lib/api";
import { SHARE_MODE } from "@/lib/config";
import { formatTimestamp } from "@/lib/format";
import { isRight, nextQuestion, optionTag, reviewList, score, steps, type Answers } from "@/lib/practice";
import { videoTitle } from "@/lib/videos";
import styles from "./alistirma.module.css";

const APP_NAME = "Video Soru Üretici";
const LETTERS = "ABCD";

/** Öğrencinin sayfası. Menü yoktur; cevaplar yalnızca bellektedir, sayfa yenilenince baştan başlar. */
export default function PracticeScreen({ token }: { token: string }) {
  const load = useCallback((signal: AbortSignal) => getPractice(token, signal), [token]);
  const { state, retry } = useLoad(load);

  if (state.phase === "ready" && state.data.questions.length > 0) return <Practice data={state.data} />;
  const invalid = state.phase === "error" && state.error instanceof ApiError && state.error.kind === "not_found";
  return (
    <>
      <div className={ui.topBar}>
        <p className={styles.brand}>
          {APP_NAME}
          {SHARE_MODE && <span className={ui.trial}>Deneme sürümü</span>}
        </p>
      </div>
      <main className={ui.plainMain}>
        <h1 className={ui.pageTitle}>Alıştırma</h1>
        {state.phase === "loading" && <p role="status">Sorular yükleniyor...</p>}
        {state.phase === "ready" && <p>Bu alıştırmada şu anda soru yok. Öğretmeniniz soru onayladığında burada görünür.</p>}
        {invalid && <p>Bu alıştırma bağlantısı geçerli değil. Bağlantıyı öğretmeninizden yeniden isteyin.</p>}
        {state.phase === "error" && !invalid && (
          <ErrorBox title="Sorular yüklenemedi." detail="Biraz sonra yeniden deneyin." onRetry={retry} />
        )}
      </main>
    </>
  );
}

function Practice({ data: { questions, video_id, title } }: { data: PracticeResponse }) {
  const total = questions.length;
  const [answers, setAnswers] = useState<Answers>(() => questions.map(() => null));
  const [current, setCurrent] = useState<number | null>(0); // null: sonuç ekranı
  const [moment, setMoment] = useState<{ seconds: number } | null>(null); // sonuç ekranında basılan an; her basış yeni nesnedir
  const headingRef = useRef<HTMLHeadingElement>(null);
  const shown = useRef(current);

  const question = current === null ? null : questions[current];
  const answer = current === null ? null : answers[current];
  const answered = answer !== null;
  const right = question !== null && isRight(question, answer);
  const progress = steps(questions, answers, current);

  // Soru değişince odak yeni başlığa geçer; ilk açılışta sayfanın odağına dokunulmaz
  useEffect(() => {
    if (shown.current === current) return;
    shown.current = current;
    headingRef.current?.focus();
  }, [current]);

  function choose(option: number) {
    if (current === null || answered) return;
    setAnswers(answers.map((a, i) => (i === current ? option : a)));
  }

  function restart() {
    setAnswers(questions.map(() => null));
    setMoment(null);
    setCurrent(0);
  }

  const progressBar = (
    <div aria-hidden="true" className={styles.steps}>
      {progress.map((step, i) => (
        <span key={i} data-step={step} />
      ))}
    </div>
  );
  const position = current === null ? "Sonuç" : `Soru ${current + 1} / ${total}`;

  // Video yalnızca cevaptan sonra yüklenir; önce ne alıntı ne de kaynak zamanı görünür
  let videoArea = <p className={styles.placeholder}>Cevapladığınızda videonun ilgili anı burada açılır</p>;
  if (question && answered) {
    videoArea =
      question.source_start_seconds === null ? (
        <p className={styles.placeholder}>Bu sorunun videodaki yeri belirlenemedi</p>
      ) : (
        <Moment key={current} videoId={video_id} seconds={question.source_start_seconds} quote={question.source_quote} />
      );
  } else if (!question) {
    videoArea =
      moment === null ? (
        <p className={styles.placeholder}>Tekrar bakmak istediğiniz anı seçtiğinizde video burada açılır</p>
      ) : (
        <Moment videoId={video_id} seconds={moment.seconds} quote={null} play={moment} />
      );
  }
  const wrong = reviewList(questions, answers);

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <p className={styles.brand}>
          {APP_NAME}
          {SHARE_MODE && <span className={ui.trial}>Deneme sürümü</span>}
        </p>
        <div className={styles.phoneProgress}>
          <p>
            <strong>{videoTitle({ title, video_id })}</strong>
            <span>{position}</span>
          </p>
          {progressBar}
        </div>
      </header>

      <main className={styles.main}>
        <div className={styles.progress}>
          {question && <strong>{position}</strong>}
          {progressBar}
        </div>

        {question ? (
          <>
            <h1
              ref={headingRef}
              tabIndex={-1}
              data-size={question.question.length > 130 ? "small" : question.question.length > 60 ? "medium" : "large"}
            >
              {question.question}
            </h1>
            <div role="group" aria-label="Seçenekler" className={styles.options}>
              {question.options.map((option, i) => {
                const tag = optionTag(i, question, answer);
                return (
                  <button
                    key={`${current}-${i}`}
                    type="button"
                    aria-pressed={i === answer}
                    aria-disabled={answered || undefined} // disabled olsaydı klavye odağı kaybolurdu
                    data-state={!answered ? undefined : i === question.correct_index ? "right" : i === answer ? "wrong" : "other"}
                    onClick={() => choose(i)}
                  >
                    <span className={styles.letter}>{LETTERS[i]}</span>
                    <span className={styles.optionText}>{option}</span>
                    {tag && <span className={styles.tag}>{tag}</span>}
                  </button>
                );
              })}
            </div>
            <div aria-live="polite" className={styles.verdict} data-right={right || undefined}>
              {answered && (
                <>
                  <p>{right ? "Doğru bildiniz" : "Bu sefer olmadı"}</p>
                  <p>{question.explanation}</p>
                </>
              )}
            </div>
            {answered && current !== null && (
              <div className={styles.action}>
                <button type="button" className={ui.bigButton} onClick={() => setCurrent(nextQuestion(current, total))}>
                  {nextQuestion(current, total) === null ? "Sonucu gör" : "Sonraki soru"}
                </button>
              </div>
            )}
          </>
        ) : (
          <>
            <h1 ref={headingRef} tabIndex={-1} data-size="result">
              {total} sorudan {score(questions, answers)} doğru
            </h1>
            {wrong.length === 0 ? (
              <p className={styles.allRight}>Bütün soruları doğru cevapladınız.</p>
            ) : (
              <div className={styles.review}>
                <h2>Videoda tekrar bakın</h2>
                <ul>
                  {wrong.map((q, i) => (
                    <li key={i}>
                      {q.source_start_seconds === null ? (
                        <span className={styles.noMoment}>yeri belirsiz</span>
                      ) : (
                        <button
                          type="button"
                          aria-label={`Videoyu ${formatTimestamp(q.source_start_seconds)} anından oynat`}
                          onClick={() => q.source_start_seconds !== null && setMoment({ seconds: q.source_start_seconds })}
                        >
                          {formatTimestamp(q.source_start_seconds)}
                        </button>
                      )}
                      <span>{q.question}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className={styles.action}>
              <button type="button" className={ui.bigButton} onClick={restart}>
                Baştan çöz
              </button>
            </div>
          </>
        )}
      </main>

      <section
        aria-label="Video"
        className={styles.video}
        data-empty={(question ? !answered : moment === null) || undefined}
      >
        {videoArea}
      </section>
      <p className={styles.note}>{videoTitle({ title, video_id })}. Bu sorular alıştırma içindir, not verilmez.</p>
    </div>
  );
}

interface MomentProps {
  videoId: string;
  seconds: number;
  quote: string | null;
  play?: { seconds: number }; // kullanıcının bastığı an; verilmezse video kendiliğinden oynamaz
}

/** Oynatıcı, alıntı ve "Bu anı izle". */
function Moment({ videoId, seconds, quote, play }: MomentProps) {
  const player = useYouTubePlayer(videoId, seconds);
  const { playFrom } = player;
  useEffect(() => {
    if (play) playFrom(play.seconds);
  }, [play, playFrom]);
  const unavailable = player.status === "blocked" || player.status === "failed";
  return (
    <>
      <VideoBox player={player} videoId={videoId} seconds={seconds} />
      {quote && (
        <p className={ui.quote}>
          <span className={ui.highlight}>{quote}</span>
        </p>
      )}
      {!unavailable && (
        <button type="button" className={styles.watch} disabled={player.status !== "ready"} onClick={() => playFrom(seconds)}>
          <svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true">
            <path d="M6 3.5v13l11-6.5z" fill="currentColor" />
          </svg>
          Bu anı izle, {formatTimestamp(seconds)}
        </button>
      )}
    </>
  );
}
