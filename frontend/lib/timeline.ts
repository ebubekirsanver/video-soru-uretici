// Zaman çizgisindeki soru işaretlerinin yeri (onay ekranı).

export interface MarkPlace {
  percent: number; // çizgideki yatay yer, 0-100
  row: number; // 0: çizginin üstü; yakın işaretler 1, gerekirse 2, 3...
}

/** İşaretlerin yerini gerçek saniyelerden hesaplar; birbirine `minGap` pikselden yakın olanları alt satıra indirir.
 *  Çoğunlukla iki satır yeter; çok sıkışık sorularda yeni satır açılır ki her işarete dokunulabilsin.
 *  Kaynak zamanı olmayan soru (null) çizgide yer almaz, sonucu da null'dır. Sonuç girdiyle aynı sıradadır. */
export function placeMarks(times: (number | null)[], duration: number, width: number, minGap = 44): (MarkPlace | null)[] {
  const places: (MarkPlace | null)[] = times.map((t) =>
    t === null ? null : { percent: duration > 0 ? Math.min(100, Math.max(0, (t / duration) * 100)) : 0, row: 0 },
  );
  const sorted = places.filter((p): p is MarkPlace => p !== null).sort((a, b) => a.percent - b.percent);
  const lastX: number[] = []; // her satırdaki son işaretin yeri (piksel)
  for (const place of sorted) {
    const x = (place.percent / 100) * width;
    let row = lastX.findIndex((last) => x - last >= minGap);
    if (row === -1) row = lastX.length;
    place.row = row;
    lastX[row] = x;
  }
  return places;
}

/** Çizginin temsil ettiği süre: altyazının bitişi; bilinmiyorsa ya da bir kaynak daha gerideyse en son kaynak zamanı. */
export function timelineDuration(duration: number | null, times: (number | null)[]): number {
  return Math.max(duration ?? 0, ...times.map((t) => t ?? 0));
}
