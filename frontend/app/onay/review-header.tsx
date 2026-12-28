import Link from "next/link";
import styles from "./onay.module.css";

/** Koyu üst menü. Alıştırma bağlantısı, sayfası yazılınca eklenecek. */
export default function ReviewHeader({ current }: { current?: "list" }) {
  return (
    <header className={styles.header}>
      <Link href="/" className={styles.brand}>
        Video Soru Üretici
      </Link>
      <nav aria-label="Ana menü" className={styles.menu}>
        <Link href="/">Videolar</Link>
        <Link href="/onay" className={styles.menuActive} aria-current={current === "list" ? "page" : "true"}>
          Onay
        </Link>
      </nav>
    </header>
  );
}
