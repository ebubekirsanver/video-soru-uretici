// Çalıştırma: npm test (Node'un kendi test aracı; ek bağımlılık yok)
import assert from "node:assert/strict";
import test from "node:test";
import { nextPending, reviewSummary } from "./review.ts";
import { placeMarks, timelineDuration } from "./timeline.ts";

const rows = (places) => places.map((p) => p && p.row);

test("işaret yeri gerçek saniyeden hesaplanır", () => {
  const [a, b, c] = placeMarks([0, 500, 1000], 1000, 800);
  assert.deepEqual([a.percent, b.percent, c.percent], [0, 50, 100]);
  assert.deepEqual(rows([a, b, c]), [0, 0, 0]);
});

test("yakın işaret ikinci satıra iner (tasarımdaki sorular)", () => {
  // 340 ve 390. saniyeler 1513 saniyelik videoda 700 pikselde birbirine 23 piksel uzak
  assert.deepEqual(rows(placeMarks([134, 340, 390, 717, 1080, null], 1513, 700)), [0, 0, 1, 0, 0, null]);
});

test("aynı ya da çok yakın zamanlarda hiçbir işaret üst üste binmez", () => {
  const width = 300;
  const places = placeMarks([100, 100, 100, 105, 900], 1000, width);
  for (const [i, a] of places.entries())
    for (const b of places.slice(i + 1))
      assert.ok(a.row !== b.row || Math.abs(a.percent - b.percent) * (width / 100) >= 44);
  assert.equal(places[4].row, 0);
});

test("sıralı olmayan girdi, sınır dışı zaman ve sıfır süre", () => {
  const places = placeMarks([900, 100, 2000], 1000, 1000);
  assert.deepEqual(places.map((p) => p.percent), [90, 10, 100]);
  assert.equal(placeMarks([5], 0, 100)[0].percent, 0);
});

test("süre bilinmiyorsa son kaynak zamanı kullanılır", () => {
  assert.equal(timelineDuration(null, [10, null, 40]), 40);
  assert.equal(timelineDuration(100, [10, 40]), 100);
  assert.equal(timelineDuration(30, [40]), 40);
});

test("sonraki bekleyen soru", () => {
  assert.equal(nextPending(["pending", "approved", "pending"], 0), 2);
  assert.equal(nextPending(["pending", "approved", "approved"], 2), 0);
  assert.equal(nextPending(["approved", "rejected"], 1), 1);
});

test("özet satırı", () => {
  assert.equal(reviewSummary(["pending", "approved"]), "1 soru karar bekliyor");
  assert.equal(reviewSummary(["rejected", "approved"]), "Bitti: 1 onay, 1 ret");
});
