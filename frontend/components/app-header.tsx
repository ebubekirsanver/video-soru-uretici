import Link from "next/link";
import { SHARE_MODE } from "@/lib/config";
import ui from "./ui.module.css";

/** Koyu üst menü. Alıştırmanın menüde yeri yok: her setin kendi öğrenci bağlantısı var. */
export default function AppHeader({ current }: { current: "videos" | "review" }) {
  const item = (href: string, label: string, active: boolean) => (
    <Link href={href} className={active ? ui.menuActive : undefined} aria-current={active ? "true" : undefined}>
      {label}
    </Link>
  );
  return (
    <header className={ui.header}>
      <Link href="/" className={ui.brand}>
        Video Soru Üretici
        {SHARE_MODE && <span className={ui.trial}>Deneme sürümü</span>}
      </Link>
      <nav aria-label="Ana menü" className={ui.menu}>
        {item("/", "Videolar", current === "videos")}
        {item("/onay", "Onay", current === "review")}
      </nav>
    </header>
  );
}
