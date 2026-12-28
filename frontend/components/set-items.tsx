import Link from "next/link";
import type { SetSummary } from "@/lib/api";
import { videoTitle } from "@/lib/videos";
import ui from "./ui.module.css";

const DATE = new Intl.DateTimeFormat("tr-TR", { dateStyle: "long", timeStyle: "short" });

/** Onay ekranına giden soru setleri. */
export default function SetItems({ sets }: { sets: SetSummary[] }) {
  return (
    <ul className={ui.setList}>
      {sets.map((s) => {
        const date = DATE.format(new Date(s.created_at));
        const source = s.context_mode === "rag" ? "ilgili bölümlerden" : "bütün videodan";
        return (
          <li key={s.set_id}>
            <Link href={`/onay/${s.set_id}`} className={ui.setLink}>
              <span className={ui.setName}>{videoTitle(s)}</span>
              <span className={ui.setMeta}>{`${date}, ${source}`}</span>
              <span className={ui.setCounts}>
                {s.question_count} soru: {s.pending_count} bekliyor, {s.approved_count} onaylı, {s.rejected_count} ret
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
