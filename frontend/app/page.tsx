import AppHeader from "@/components/app-header";
import { SHARE_MODE } from "@/lib/config";
import ExampleFrame from "./example-frame";
import styles from "./home.module.css";
import SummaryForm from "./summary-form";
import VideoList from "./video-list";

export default function Home() {
  return (
    <>
      <section className={styles.hero} aria-label="Yeni video">
        <AppHeader current="videos" />
        <div className={styles.columns}>
          <div className={styles.intro}>
            <h1>Her sorunun cevabı videoda</h1>
            <p>
              Ders videosunun bağlantısını yapıştırın. Özetini, konularını ve kaynağı videoda işaretli alıştırma sorularını
              alın.
            </p>
            <SummaryForm />
            {SHARE_MODE && (
              <p>
                Bu bir bitirme projesi denemesidir. Eklediğiniz videolar ve sorular bu bağlantıya sahip diğer kişilere de
                görünür.
              </p>
            )}
          </div>
          {/* Sabit içerik; gerçek veri sanılmasın diye "Örnek" yazar */}
          <aside className={styles.example} aria-label="Örnek soru">
            <p className={styles.exampleLabel}>Örnek</p>
            <div className={styles.frame}>
              <ExampleFrame className={styles.drawing} />
              <p>
                <span>Hidrotermal bacalar … okyanus tabanında yer alan benzerleridir.</span>
              </p>
            </div>
            <div className={styles.exampleQuestion}>
              <span>2:14</span>
              <p>Hidrotermal bacalar nerede bulunur?</p>
            </div>
          </aside>
        </div>
      </section>
      <main className={styles.videos}>
        <h2>Videolarınız</h2>
        <VideoList />
      </main>
    </>
  );
}
