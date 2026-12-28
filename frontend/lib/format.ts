// Zaman, bağlantı ve kısa metin yardımcıları.

/** Saniyeyi dakika:saniye biçimine çevirir (591,2 → "9:51"); bir saatten uzunsa saat:dakika:saniye.
 *  Saniye aşağı yuvarlanır, YouTube'un gösterdiği gibi. Geçersiz ya da negatif değer "0:00" olur. */
export function formatTimestamp(seconds: number): string {
  const total = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** Videoyu verilen saniyeden açan bağlantı: https://youtu.be/<video_id>?t=<saniye> */
export function youtubeTimeUrl(videoId: string, seconds: number): string {
  const t = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
  return `https://youtu.be/${encodeURIComponent(videoId)}?t=${t}`;
}

/** "Başlık: açıklama" biçimindeki konudan yalnızca başlığı alır; iki nokta yoksa metnin tamamı. */
export function topicTitle(topic: string): string {
  const cut = topic.indexOf(":");
  const title = cut > 0 ? topic.slice(0, cut) : topic;
  return title.trim() || topic.trim();
}

const ONES = ["", "i", "si", "ü", "ü", "i", "sı", "si", "i", "u"];

/** 6'dan az soru çıktığında: "6 konudan 5'i için soru üretildi". Eksik yoksa null. */
export function missingQuestionsNote(requested: number, returned: number): string | null {
  if (returned >= requested) return null;
  // En çok 10 konu istenebilir: 10'un eki "u", 0'ınki "ı"
  const suffix = returned % 10 ? ONES[returned % 10] : returned ? "u" : "ı";
  return `${requested} konudan ${returned}'${suffix} için soru üretildi`;
}
