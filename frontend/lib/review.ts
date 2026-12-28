// Öğretmen onayının ekrandan bağımsız kuralları ve metinleri.
import type { DecisionStatus, SupportLabel } from "./api";

// Kodlar ve sıraları backend/app/schemas.py, RejectReason ile aynıdır (tests/test_sets.py denetler)
export const REJECT_REASONS = [
  { code: "not_in_video", label: "Doğru cevap videoda yok" },
  { code: "multiple_correct", label: "Birden fazla doğru seçenek" },
  { code: "wrong_key", label: "İşaretlenen cevap yanlış" },
  { code: "wording", label: "Anlatım ya da yazım hatası" },
  { code: "caption_error", label: "Altyazı tanıma hatası" },
  { code: "bloom_mismatch", label: "Bloom düzeyi uymuyor" },
  { code: "duplicate", label: "Başka bir sorunun tekrarı" },
  { code: "other", label: "Diğer" },
];

export const NOTE_MAX_LENGTH = 500;

export const STATUS_TEXT: Record<DecisionStatus, string> = {
  pending: "bekliyor",
  approved: "onaylandı",
  rejected: "reddedildi",
};

/** Alıntı-cevap destek kontrolünün sonucu. Bir model değerlendirmesidir, kesin değildir; metin bunu söyler. */
export const SUPPORT_TEXT: Record<SupportLabel, string> = {
  destekliyor: "Model değerlendirmesi: alıntı cevabı destekliyor. Kesin değildir.",
  kısmen: "Model değerlendirmesi: alıntı cevabı kısmen destekliyor. Kesin değildir.",
  desteklemiyor: "Model değerlendirmesi: alıntı cevabı desteklemiyor. Kesin değildir.",
  "kontrol edilmedi": "Model değerlendirmesi yapılmadı: alıntı transkriptte bulunamadı.",
  "kontrol edilemedi": "Model değerlendirmesi alınamadı.",
};

export function reasonLabel(code: string): string {
  return REJECT_REASONS.find((r) => r.code === code)?.label ?? code;
}

/** Verilen sorudan sonraki ilk bekleyen soru (sona gelince başa döner); bekleyen yoksa aynı soru. */
export function nextPending(statuses: DecisionStatus[], current: number): number {
  for (let step = 1; step < statuses.length; step++) {
    const i = (current + step) % statuses.length;
    if (statuses[i] === "pending") return i;
  }
  return current;
}

export function reviewSummary(statuses: DecisionStatus[]): string {
  const count = (s: DecisionStatus) => statuses.filter((x) => x === s).length;
  const left = count("pending");
  return left ? `${left} soru karar bekliyor` : `Bitti: ${count("approved")} onay, ${count("rejected")} ret`;
}
