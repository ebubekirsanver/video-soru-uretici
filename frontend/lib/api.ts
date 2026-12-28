// Backend ile konuşan istek kodu. Bileşenler fetch'i doğrudan kullanmaz, buradaki fonksiyonları çağırır.
// Türler backend/app/schemas.py ile aynıdır; orası değişirse burası da güncellenmeli.

import { API_URL, SHARE_MODE } from "./config";

export interface SummaryTopic {
  title: string;
  start_seconds: number; // modelin verdiği değer
  // true: değer isteme verilen blok etiketlerinden biri. Konunun videoda
  // gerçekten o anda başladığını göstermez.
  start_verified: boolean;
}

/** AS1 koşulu. rag: konu için erişilen transkript parçaları; full: transkriptin tamamı. */
export type ContextMode = "full" | "rag";

/** Arka planda yapılacak iş (backend/app/routers_jobs.py). summary: kayıtlı özet varsa iş bitmiş döner. */
export type JobRequest =
  | { kind: "summary"; url: string; detailed?: boolean; regenerate?: boolean }
  | ({ kind: "questions" } & SetRequest);

export interface Job {
  job_id: string;
  kind: "summary" | "questions";
  video_id: string;
  status: "queued" | "running" | "done" | "failed";
  result_id: string | null; // summary: video kimliği; questions: set kimliği (hiç soru çıkmadıysa null)
  error: { status_code: number; detail: string } | null;
}

export interface SetRequest {
  url: string;
  context_mode: ContextMode;
  count: number; // konu sayısı; backend Bloom düzeylerini kendisi eşlesin diye 6 olmalı
  // true ise doğrulanmış soru sayısı kadar ek, ücretli model çağrısı yapılır; backend varsayılanı false
  check_support?: boolean;
}

/** destekliyor / kısmen / desteklemiyor: modelin değerlendirmesi.
 *  kontrol edilmedi: alıntı transkriptte bulunamadığı için çağrı yapılmadı.
 *  kontrol edilemedi: çağrı başarısız oldu ya da model geçersiz yanıt verdi. */
export type SupportLabel = "destekliyor" | "kısmen" | "desteklemiyor" | "kontrol edilmedi" | "kontrol edilemedi";

/** Alıntı-cevap destek kontrolü. Bir model değerlendirmesidir; kesin doğru değildir. */
export interface SupportOut {
  label: SupportLabel;
  reason: string; // en fazla bir cümlelik gerekçe
}

// --- Soru setleri ve öğretmen onayı (backend/app/routers_sets.py) ---

export type DecisionStatus = "approved" | "rejected" | "pending";

export interface QuestionState {
  status: DecisionStatus; // son karar; hiç karar yoksa pending
  reasons: string[]; // gerekçe kodları (etiketleri lib/review.ts)
  note: string | null;
  decided_at: string | null;
}

export interface SetQuestion extends QuestionState {
  question_id: string;
  position: number; // üretimdeki sıra; liste kaynak zamanına göre gelir
  question: string;
  options: string[]; // 4 seçenek
  correct_index: number; // 0-3
  explanation: string;
  // Doğrulandıysa transkriptteki metin; doğrulanamadıysa modelin yazdığı alıntı
  source_quote: string;
  source_start_seconds: number | null; // alıntının başladığı altyazı satırı; doğrulanamadıysa null
  topic?: string | null; // çoğunlukla "Başlık: açıklama"
  bloom_level?: string | null; // hedef düzey; sorunun gerçekten bu düzeyde olduğu iddia edilmez
  support?: SupportOut; // yalnızca destek kontrolü yapıldıysa
}

export interface SetResponse {
  set_id: string | null; // model hiç soru üretmediyse set saklanmaz
  video_id: string;
  title: string | null;
  practice_token: string | null; // öğrenci bağlantısı oluşturulduysa
  duration_seconds: number | null; // altyazının bitişi; videonun gerçek süresi olmayabilir
  requested_count: number; // istenen konu sayısı
  returned_count: number;
  questions: SetQuestion[];
}

export interface SetSummary {
  set_id: string;
  video_id: string;
  title: string | null;
  practice_token: string | null;
  created_at: string;
  context_mode: ContextMode;
  question_count: number;
  pending_count: number;
  approved_count: number;
  rejected_count: number;
}

export interface DecisionRequest {
  decision: DecisionStatus;
  reasons?: string[]; // yalnızca rejected ile, en az bir tane
  note?: string; // en çok 500 karakter
}

export interface DecisionResponse extends QuestionState {
  question_id: string;
}

// --- Videolar (backend/app/routers_videos.py) ---

export interface VideoSummary {
  video_id: string;
  title: string | null; // YouTube'dan alınamadıysa null
  duration_seconds: number | null;
  has_summary: boolean;
  last_set: SetSummary | null;
}

/** Ayrıntılı özetin bir bölümü. failed ise (yalnızca eski sürümlerde) yalnızca başlık ve zaman vardır. */
export interface SummarySection {
  title: string;
  start_seconds: number;
  start_verified: boolean; // false: başlangıç yaklaşık
  failed: boolean;
  description: string; // boşsa yerine facts gösterilir
  facts: string[];
  key_points: string[];
  quote: string | null; // altyazıda bulunamadıysa null
  quote_start_seconds: number | null;
}

export interface DetailedSummary {
  overview: string;
  sections: SummarySection[];
  terms: { term: string; definition: string }[];
  gaps: { start_seconds: number; end_seconds: number }[]; // bilgi çıkarılamayan aralıklar
}

export interface VideoResponse {
  video_id: string;
  title: string | null;
  duration_seconds: number | null;
  summary: string | null; // eski biçimli özet; yoksa null
  topics: SummaryTopic[]; // eski biçimli özetin konuları
  detailed_summary: DetailedSummary | null; // henüz çıkarılmadıysa null
}

// --- Öğrenci alıştırması (backend/app/routers_practice.py) ---

export interface PracticeQuestion {
  question: string;
  options: string[];
  correct_index: number;
  explanation: string;
  source_quote: string | null; // transkriptte bulunamadıysa null
  source_start_seconds: number | null;
}

export interface PracticeResponse {
  video_id: string;
  title: string | null;
  duration_seconds: number | null;
  questions: PracticeQuestion[]; // yalnızca onaylı sorular
}

/** Hatanın türü: arayüz her birine ayrı, sade bir Türkçe mesaj gösterir. */
export type ApiErrorKind =
  | "no_access" // 401: paylaşım modunda erişim çerezi yok ya da geçersiz
  | "limit" // 403, 413, 429: deneme sürümünün sınırı; açıklama sunucudan gelir
  | "job_lost" // sunucu işi tanımıyor (yeniden başlamış)
  | "invalid_url" // 422: backend bağlantıyı geçersiz buldu
  | "invalid_request" // 422: istek gövdesi şemaya uymadı (doğrulama listesi)
  | "transcript_unavailable" // 404: altyazı yok / kapalı / video erişilemiyor / temizlikten sonra boş
  | "llm_not_configured" // 503: sunucuda OpenAI API anahtarı tanımlı değil
  | "protected_video" // 409: video ana deney listesinde
  | "no_approved" // 409: sette onaylı soru yok, alıştırma oluşturulamaz
  | "protected_list_unavailable" // 503: ana deney listesi okunamadı
  | "not_found" // 404: kayıt yok (video, set, soru ya da alıştırma)
  | "youtube_blocked" // 503: YouTube bu ağdan gelen istekleri engelledi
  | "llm_failed" // 502: OpenAI çağrısı başarısız ya da yanıt bozuk
  | "server" // diğer HTTP hataları (ör. 500)
  | "network" // sunucuya hiç ulaşılamadı (kapalı, yanlış adres ya da CORS)
  | "timeout"; // sunucu belirlenen sürede yanıt vermedi

export class ApiError extends Error {
  kind: ApiErrorKind;
  status: number | null;
  detail: string | null; // backend'in verdiği ham mesaj (varsa)

  constructor(kind: ApiErrorKind, status: number | null, detail: string | null) {
    super(detail ?? kind);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
    this.detail = detail;
  }
}

// Uzun üretimler arka planda yapılır (lib/jobs.ts); isteklerin kendisi kısa sürer
const TIMEOUT_MS = 20_000;

interface RequestOptions {
  signal?: AbortSignal; // bileşen kapanınca isteği iptal etmek için
}

const JSON_HEADERS = { "Content-Type": "application/json" };

/** FastAPI hata gövdesinden okunabilir metni çıkarır: {"detail": "..."} ya da {"detail": [{msg}, ...]}. */
function readDetail(body: unknown): string | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : null))
      .filter((m): m is string => Boolean(m));
    return messages.length ? messages.join("; ") : null;
  }
  return null;
}

function kindForStatus(status: number, body: unknown, notFound: ApiErrorKind): ApiErrorKind {
  if (status === 401) return "no_access";
  if (status === 403 || status === 413 || status === 429) return "limit";
  if (status === 422) {
    // Bağlantı hatası metin, şema hatası liste olarak gelir
    const isList = Boolean(body && typeof body === "object" && Array.isArray((body as { detail?: unknown }).detail));
    return isList ? "invalid_request" : "invalid_url";
  }
  if (status === 404) return notFound;
  if (status === 409) return readDetail(body)?.includes("onaylı soru yok") ? "no_approved" : "protected_video";
  if (status === 503) {
    // Hata türü yalnızca çalıştırma kaydında; API yanıtında ayırt edici olan mesajın kendisi
    const detail = readDetail(body);
    if (detail?.includes("Ana deney listesi")) return "protected_list_unavailable";
    return detail?.includes("YouTube") && detail.includes("engelledi") ? "youtube_blocked" : "llm_not_configured";
  }
  // Açıklaması olmayan 502 backend'den değil, tünelden ya da ara sunucudan gelir
  if (status === 502 && readDetail(body)) return "llm_failed";
  return "server";
}

function postJson<T>(path: string, payload: unknown, options?: RequestOptions, notFound?: ApiErrorKind): Promise<T> {
  return requestJson<T>(path, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(payload) }, options, notFound);
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  options: RequestOptions = {},
  notFound: ApiErrorKind = "transcript_unavailable", // 404'ün anlamı uç noktaya göre değişir
): Promise<T> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, signal });
  } catch (err) {
    // Kullanıcı ya da bileşen iptal ettiyse hatayı olduğu gibi ilet
    if (options.signal?.aborted) throw err;
    if (timeout.aborted) throw new ApiError("timeout", null, null);
    throw new ApiError("network", null, null);
  }

  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    body = null; // JSON olmayan yanıt (ör. vekil sunucu hata sayfası)
  }

  if (!res.ok) throw new ApiError(kindForStatus(res.status, body, notFound), res.status, readDetail(body));
  return body as T;
}

function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return requestJson<T>(path, { cache: "no-store" }, { signal }, "not_found");
}

/** Davet kodunu erişim çerezine çevirir (yalnızca paylaşım modu). */
export function openAccess(code: string): Promise<unknown> {
  return postJson("/api/access", { code });
}

/** Özet ya da soru üretimini sıraya koyar ve hemen döner. Aynı video ve tür için süren iş varsa onu verir. */
export function createJob(request: JobRequest, signal?: AbortSignal): Promise<Job> {
  return postJson<Job>("/api/jobs", request, { signal }, "not_found");
}

export function getJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return getJson<Job>(`/api/jobs/${encodeURIComponent(jobId)}`, signal);
}

/** Videonun süren işleri. */
export function getActiveJobs(videoId: string, signal?: AbortSignal): Promise<Job[]> {
  return getJson<Job[]>(`/api/jobs?video_id=${encodeURIComponent(videoId)}`, signal);
}

/** Başarısız işin hatası, aynı istek doğrudan yapılmış gibi. */
export function jobError(error: { status_code: number; detail: string }): ApiError {
  return new ApiError(kindForStatus(error.status_code, error, "transcript_unavailable"), error.status_code, error.detail);
}

/** Kayıtlı videolar, en son işlem yapılan üstte. */
export function getVideos(signal?: AbortSignal): Promise<VideoSummary[]> {
  return getJson<VideoSummary[]>("/api/videos", signal);
}

export function getVideo(videoId: string, signal?: AbortSignal): Promise<VideoResponse> {
  return getJson<VideoResponse>(`/api/videos/${encodeURIComponent(videoId)}`, signal);
}

/** Saklanan setler, yeniden eskiye. */
export function getSets(signal?: AbortSignal): Promise<SetSummary[]> {
  return getJson<SetSummary[]>("/api/sets", signal);
}

/** Set, soruları (kaynak zamanına göre) ve güncel durumları. */
export function getSet(setId: string, signal?: AbortSignal): Promise<SetResponse> {
  return getJson<SetResponse>(`/api/sets/${encodeURIComponent(setId)}`, signal);
}

/** Öğrenci bağlantısının kodunu üretir; kod varsa aynısı döner. */
export function createPractice(setId: string): Promise<{ practice_token: string }> {
  return postJson(`/api/sets/${encodeURIComponent(setId)}/practice`, {}, undefined, "not_found");
}

/** Öğrencinin göreceği sorular: yalnızca o anda onaylı olanlar. */
export function getPractice(token: string, signal?: AbortSignal): Promise<PracticeResponse> {
  return getJson<PracticeResponse>(`/api/practice/${encodeURIComponent(token)}`, signal);
}

/** Öğretmen kararını kaydeder; dönen değer sorunun sunucudaki yeni durumudur. */
export function sendDecision(setId: string, questionId: string, body: DecisionRequest): Promise<DecisionResponse> {
  return postJson<DecisionResponse>(
    `/api/sets/${encodeURIComponent(setId)}/questions/${encodeURIComponent(questionId)}/decision`,
    body,
    undefined,
    "not_found",
  );
}

/** Hatayı kullanıcıya gösterilecek sade Türkçe başlık ve açıklamaya çevirir. */
export function describeError(err: unknown): { title: string; detail: string | null } {
  if (!(err instanceof ApiError)) {
    return { title: "Beklenmeyen bir hata oluştu.", detail: err instanceof Error ? err.message : null };
  }
  switch (err.kind) {
    case "no_access":
      return { title: "Bu sayfayı açmak için size gönderilen davet bağlantısını kullanın.", detail: null };
    case "limit":
      return { title: err.detail ?? "Deneme sürümünün sınırına ulaşıldı.", detail: null };
    case "job_lost":
      return { title: "İş yarıda kaldı, yeniden deneyin.", detail: null };
    case "invalid_url":
      return { title: "Bağlantı geçerli bir YouTube videosu değil.", detail: err.detail };
    case "invalid_request":
      return { title: "İstek sunucu tarafından kabul edilmedi.", detail: err.detail };
    case "transcript_unavailable":
      // Backend'in mesajları zaten Türkçe ve sade (ör. "Bu videoda altyazılar kapalı.")
      return { title: "Bu videonun altyazısı alınamadı.", detail: err.detail };
    case "llm_not_configured":
      if (SHARE_MODE) return { title: "Üretim şu an yapılamıyor.", detail: "Bağlantıyı gönderen kişiye haber verin." };
      return {
        title: "Sunucuda OpenAI API anahtarı tanımlı değil.",
        detail: "Backend'deki .env dosyasına OPENAI_API_KEY eklenip sunucu yeniden başlatılmalı.",
      };
    case "protected_video":
      return {
        title: "Bu video ana deney listesinde.",
        detail: "Ana deney bitmeden bu videonun özeti çıkarılamaz ve sorusu üretilemez. Başka bir video deneyin.",
      };
    case "protected_list_unavailable":
      return {
        title: "Özet ve soru üretimi şu an kapalı.",
        detail: "Sunucu ana deney video listesini okuyamadı. Liste okunmadan üretim yapılmaz.",
      };
    case "no_approved":
      return { title: "Bu sette onaylı soru yok.", detail: "Önce en az bir soruyu onaylayın." };
    case "not_found":
      return { title: "Kayıt bulunamadı.", detail: err.detail };
    case "youtube_blocked":
      // Backend'in mesajı zaten Türkçe ve ne yapılacağını söylüyor
      return { title: err.detail ?? "YouTube bu ağdan gelen istekleri geçici olarak engelledi.", detail: null };
    case "llm_failed":
      // Ayrıntı OpenAI'den geldiği için İngilizce olabilir; başlık sade Türkçe
      return { title: "Yapay zekâ servisinden geçerli bir yanıt alınamadı. Biraz sonra yeniden deneyin.", detail: err.detail };
    case "network":
      if (SHARE_MODE) return { title: "Sunucuya ulaşılamadı.", detail: "Deneme kapatılmış olabilir. Bağlantıyı gönderen kişiye sorun." };
      return {
        title: "Sunucuya ulaşılamadı.",
        detail: `Backend çalışıyor mu? Adres: ${API_URL}. Sayfayı localhost:3000 adresinden açtığınızdan emin olun.`,
      };
    case "timeout":
      return { title: "Sunucu zamanında yanıt vermedi.", detail: "Biraz sonra yeniden deneyin." };
    default:
      return {
        title: "Sunucuda beklenmeyen bir hata oluştu.",
        detail: err.status ? `HTTP ${err.status}${err.detail ? `: ${err.detail}` : ""}` : err.detail,
      };
  }
}
