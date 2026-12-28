import assert from "node:assert/strict";
import test from "node:test";
import { formatTimestamp, missingQuestionsNote, topicTitle } from "./format.ts";
import { nextQuestion, optionTag, reviewList, score, steps } from "./practice.ts";
import { videoStatus, videoTitle } from "./videos.ts";

const questions = [{ correct_index: 0 }, { correct_index: 2 }, { correct_index: 1 }];

test("puan yalnızca doğru cevapları sayar", () => {
  assert.equal(score(questions, [0, 1, 1]), 2);
  assert.equal(score(questions, [null, null, null]), 0);
  assert.equal(score([], []), 0);
});

test("sıradaki soru, sondan sonra sonuç", () => {
  assert.equal(nextQuestion(0, 3), 1);
  assert.equal(nextQuestion(2, 3), null);
  assert.equal(nextQuestion(0, 1), null);
});

test("tekrar listesi yanlışları sırayla verir", () => {
  assert.deepEqual(reviewList(questions, [1, 2, 0]), [questions[0], questions[2]]);
  assert.deepEqual(reviewList(questions, [0, 2, 1]), []);
});

test("ilerleme çizgisi", () => {
  assert.deepEqual(steps(questions, [0, null, null], 1), ["right", "current", "todo"]);
  assert.deepEqual(steps(questions, [0, 1, null], 1), ["right", "wrong", "todo"]);
  assert.deepEqual(steps(questions, [1, 2, 1], null), ["wrong", "right", "right"]);
});

test("seçenek yazısı cevaptan önce hiçbir şey açık etmez", () => {
  const q = { correct_index: 2 };
  assert.deepEqual([0, 1, 2, 3].map((i) => optionTag(i, q, null)), [null, null, null, null]);
  assert.deepEqual([0, 1, 2, 3].map((i) => optionTag(i, q, 1)), [null, "Cevabınız", "Doğru cevap", null]);
  assert.deepEqual([0, 1, 2, 3].map((i) => optionTag(i, q, 2)), [null, null, "Doğru", null]);
});

const status = (counts, practice_token = null) => {
  const [pending_count, approved_count, rejected_count] = counts;
  return videoStatus({ video_id: "v", last_set: { set_id: "s", pending_count, approved_count, rejected_count, practice_token } });
};

test("ana sayfa durum cümleleri ve bağlantıları", () => {
  assert.deepEqual(videoStatus({ video_id: "v", last_set: null }), { text: "Özet hazır, soru üretilmedi", action: "Soru üret", href: "/video/v" });
  assert.deepEqual(status([4, 2, 0]), { text: "4 soru karar bekliyor", action: "Onaya git", href: "/onay/s" });
  assert.equal(status([1, 2, 0], "k").text, "1 soru karar bekliyor"); // yayında olsa da bekleyen önce gelir
  assert.equal(status([0, 6, 0]).text, "6 soru onaylandı");
  assert.equal(status([0, 5, 1]).text, "5 soru onaylandı, 1 soru reddedildi");
  assert.deepEqual(status([0, 0, 6], "k"), { text: "Bütün sorular reddedildi", action: "Onaya git", href: "/onay/s" });
  assert.deepEqual(status([0, 5, 1], "k"), { text: "5 soru yayında, 1 soru reddedildi", action: "Alıştırmayı aç", href: "/alistirma/k" });
  assert.equal(videoTitle({ title: null, video_id: "abc" }), "Video abc");
});

test("metin yardımcıları", () => {
  assert.equal(missingQuestionsNote(6, 6), null);
  assert.equal(missingQuestionsNote(6, 5), "6 konudan 5'i için soru üretildi");
  assert.equal(missingQuestionsNote(6, 3), "6 konudan 3'ü için soru üretildi");
  assert.equal(missingQuestionsNote(10, 9), "10 konudan 9'u için soru üretildi");
  assert.equal(topicTitle("Kırılma: ışık yön değiştirir"), "Kırılma");
  assert.equal(formatTimestamp(693.2), "11:33");
});
