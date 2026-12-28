// Öğrenci alıştırmasının ekrandan bağımsız hesapları. Cevaplar yalnızca bellektedir, sunucuya gitmez.

/** Her sorunun seçilen şıkkı; cevaplanmadıysa null. Sorularla aynı sıradadır. */
export type Answers = (number | null)[];

interface Keyed {
  correct_index: number;
}

export function isRight(question: Keyed, answer: number | null): boolean {
  return answer !== null && answer === question.correct_index;
}

export function score(questions: Keyed[], answers: Answers): number {
  return questions.filter((q, i) => isRight(q, answers[i] ?? null)).length;
}

/** Sıradaki sorunun yeri; son sorudan sonra null (sonuç ekranı). */
export function nextQuestion(current: number, total: number): number | null {
  return current + 1 < total ? current + 1 : null;
}

/** Videoda tekrar bakılacaklar: doğru cevaplanmayan sorular, alıştırmadaki sırayla. */
export function reviewList<T extends Keyed>(questions: T[], answers: Answers): T[] {
  return questions.filter((q, i) => !isRight(q, answers[i] ?? null));
}

export type Step = "right" | "wrong" | "current" | "todo";

/** İlerleme çizgisi. `current` null ise alıştırma bitmiştir. */
export function steps(questions: Keyed[], answers: Answers, current: number | null): Step[] {
  return questions.map((q, i) => {
    const answer = answers[i] ?? null;
    if (answer !== null) return isRight(q, answer) ? "right" : "wrong";
    return i === current ? "current" : "todo";
  });
}

/** Cevaptan sonra seçeneğin yanındaki yazı; durum yalnızca renkle anlatılmasın diye. */
export function optionTag(option: number, question: Keyed, answer: number | null): "Doğru" | "Doğru cevap" | "Cevabınız" | null {
  if (answer === null) return null;
  if (option === question.correct_index) return answer === option ? "Doğru" : "Doğru cevap";
  return option === answer ? "Cevabınız" : null;
}
