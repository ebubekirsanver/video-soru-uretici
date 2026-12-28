import ui from "@/components/ui.module.css";
import type { DetailedSummary as Data } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import styles from "./video.module.css";

interface Props {
  data: Data;
  onPlay: (seconds: number) => void; // videoyu o andan oynatır
}

/** Ayrıntılı özet: Kısaca, bölümler ve (varsa) kavramlar. */
export default function DetailedSummary({ data, onPlay }: Props) {
  const time = (seconds: number, label: string) => (
    <button type="button" className={styles.time} aria-label={`Videoyu ${formatTimestamp(seconds)} anından oynat: ${label}`} onClick={() => onPlay(seconds)}>
      {formatTimestamp(seconds)}
    </button>
  );

  return (
    <>
      <section>
        <h2>Kısaca</h2>
        <p className={styles.text}>{data.overview}</p>
      </section>

      <nav aria-labelledby="contents-title">
        <h2 id="contents-title">Bölümler</h2>
        <ol className={styles.topics}>
          {data.sections.map((s, i) => (
            <li key={i}>
              {time(s.start_seconds, s.title)}
              <a href={`#bolum-${i + 1}`}>{s.title}</a>
            </li>
          ))}
        </ol>
      </nav>

      {data.sections.map((s, i) => (
        <section key={i} id={`bolum-${i + 1}`} className={styles.section} aria-labelledby={`bolum-${i + 1}-baslik`}>
          <div className={styles.sectionHead}>
            <h3 id={`bolum-${i + 1}-baslik`}>
              {s.title}
              {!s.start_verified && <span> (başlangıcı yaklaşık)</span>}
            </h3>
            {time(s.start_seconds, s.title)}
          </div>
          {s.failed ? (
            <p className={styles.failed}>Bu bölümün özeti çıkarılamadı.</p>
          ) : (
            <>
              {s.description ? (
                <p className={styles.text}>{s.description}</p>
              ) : (
                <ul className={styles.points}>
                  {s.facts.map((fact, j) => (
                    <li key={j}>{fact}</li>
                  ))}
                </ul>
              )}
              {s.key_points.length > 0 && (
                <>
                  <h4>Akılda kalsın</h4>
                  <ul className={styles.points}>
                    {s.key_points.map((point, j) => (
                      <li key={j}>{point}</li>
                    ))}
                  </ul>
                </>
              )}
              {s.quote !== null && s.quote_start_seconds !== null && (
                <div className={styles.source}>
                  {time(s.quote_start_seconds, "alıntı")}
                  <blockquote>
                    <span className={ui.highlight}>{s.quote}</span>
                  </blockquote>
                </div>
              )}
            </>
          )}
        </section>
      ))}

      {data.terms.length > 0 && (
        <section>
          <h2>Kavramlar</h2>
          <dl className={styles.terms}>
            {data.terms.map((t) => (
              <div key={t.term}>
                <dt>{t.term}</dt>
                <dd>{t.definition}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {data.gaps.length > 0 && (
        <p className={styles.note}>
          Videonun şu aralıkları özete alınamadı:{" "}
          {data.gaps.map((g) => `${formatTimestamp(g.start_seconds)}–${formatTimestamp(g.end_seconds)}`).join(", ")}.
        </p>
      )}

      <p className={styles.note}>
        Özeti yapay zekâ videonun altyazısından yazar; hata içerebilir. Sarı alıntılar altyazıda bulunan sözlerdir.
      </p>
    </>
  );
}
