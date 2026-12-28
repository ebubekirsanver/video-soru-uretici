// Ana sayfadaki "Videolarınız" listesinin durum cümlesi ve tek işlem bağlantısı.
import type { VideoSummary } from "./api";

export interface VideoStatus {
  text: string;
  action: string;
  href: string;
}

export function videoStatus(video: Pick<VideoSummary, "video_id" | "last_set">): VideoStatus {
  const set = video.last_set;
  if (!set) return { text: "Özet hazır, soru üretilmedi", action: "Soru üret", href: `/video/${video.video_id}` };

  const review = { action: "Onaya git", href: `/onay/${set.set_id}` };
  if (set.pending_count > 0) return { text: `${set.pending_count} soru karar bekliyor`, ...review };
  if (set.approved_count === 0) return { text: "Bütün sorular reddedildi", ...review };

  const rejected = set.rejected_count > 0 ? `, ${set.rejected_count} soru reddedildi` : "";
  if (set.practice_token) {
    return { text: `${set.approved_count} soru yayında${rejected}`, action: "Alıştırmayı aç", href: `/alistirma/${set.practice_token}` };
  }
  return { text: `${set.approved_count} soru onaylandı${rejected}`, ...review };
}

/** Başlık alınamadıysa video kimliği gösterilir. */
export function videoTitle(video: { title: string | null; video_id: string }): string {
  return video.title ?? `Video ${video.video_id}`;
}
