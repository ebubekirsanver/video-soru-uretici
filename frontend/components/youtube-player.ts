"use client";

// YouTube IFrame Player API sarmalayıcısı: https://developers.google.com/youtube/iframe_api_reference
import { useCallback, useEffect, useRef, useState } from "react";

interface YTPlayer {
  cueVideoById(options: { videoId: string; startSeconds: number }): void;
  loadVideoById(options: { videoId: string; startSeconds: number }): void; // hazırlar ve oynatır
  playVideo(): void;
  pauseVideo(): void;
  seekTo(seconds: number, allowSeekAhead: boolean): void;
  getPlayerState(): number;
  destroy(): void;
}

interface YTNamespace {
  Player: new (element: HTMLElement, options: Record<string, unknown>) => YTPlayer;
}

declare global {
  interface Window {
    YT?: YTNamespace;
    onYouTubeIframeAPIReady?: () => void;
  }
}

const PLAYING = 1;
const PAUSED = 2;
const BUFFERING = 3;
const LOAD_TIMEOUT_MS = 15_000;
let apiPromise: Promise<YTNamespace> | null = null;

/** API betiğini bir kez yükler; yüklenemezse sonraki deneme yeniden ister. */
function loadApi(): Promise<YTNamespace> {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  apiPromise ??= new Promise<YTNamespace>((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT!);
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.onerror = () => {
      script.remove();
      apiPromise = null;
      reject(new Error("YouTube oynatıcısı yüklenemedi"));
    };
    document.head.append(script);
  });
  return apiPromise;
}

export type PlayerStatus = "loading" | "ready" | "blocked" | "failed"; // blocked: video gömmeye kapalı (101 / 150)

/**
 * Kural: kullanıcı bir zamana bastıysa `playFrom` o andan oynatır; yalnızca soru değiştiyse `hold` oynatmaz.
 * İkisi de oynatıcı hazır olmadan çağrılabilir; son istek hazır olunca uygulanır.
 */
export function useYouTubePlayer(videoId: string, initialSeconds: number | null = null) {
  const hostRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<YTPlayer | null>(null); // yalnızca hazır olduktan sonra dolu
  const wanted = useRef({ seconds: initialSeconds ?? 0, play: false }); // son istek
  const starting = useRef(false); // oynatma istendi, video henüz başlamadı
  const [status, setStatus] = useState<PlayerStatus>("loading");
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    let closed = false;
    let created: YTPlayer | null = null;
    setStatus("loading");
    // YouTube verilen öğeyi iframe ile değiştirir; React'in öğesi yerine içine eklenen bir öğe verilir
    const target = document.createElement("div");
    hostRef.current?.append(target);
    const timer = window.setTimeout(() => setStatus((s) => (s === "loading" ? "failed" : s)), LOAD_TIMEOUT_MS);

    loadApi()
      .then((YT) => {
        if (closed) return;
        created = new YT.Player(target, {
          host: "https://www.youtube-nocookie.com",
          width: "100%",
          height: "100%",
          videoId,
          playerVars: { start: Math.floor(wanted.current.seconds), playsinline: 1, rel: 0, origin: window.location.origin },
          events: {
            onReady: () => {
              if (closed) return;
              playerRef.current = created;
              // Yükleme sürerken bir zamana basılmış ya da başka soru seçilmiş olabilir
              const { seconds, play } = wanted.current;
              starting.current = play;
              if (play) created?.loadVideoById({ videoId, startSeconds: seconds });
              else created?.cueVideoById({ videoId, startSeconds: seconds });
              setStatus((s) => (s === "blocked" ? s : "ready"));
            },
            onStateChange: (event: { data: number }) => {
              if (closed) return;
              if (event.data === PLAYING) starting.current = false;
              setPlaying(event.data === PLAYING);
            },
            // Tarayıcı kendiliğinden oynatmayı engelledi: video o ana hazır bekler
            onAutoplayBlocked: () => {
              if (closed) return;
              starting.current = false;
              created?.cueVideoById({ videoId, startSeconds: wanted.current.seconds });
            },
            onError: (event: { data: number }) => {
              if (!closed) setStatus(event.data === 101 || event.data === 150 ? "blocked" : "failed");
            },
          },
        });
      })
      .catch(() => !closed && setStatus("failed"));

    return () => {
      closed = true;
      window.clearTimeout(timer);
      playerRef.current = null;
      created?.destroy();
      hostRef.current?.replaceChildren();
    };
  }, [videoId]);

  /** O andan oynatır; video ekranda değilse önce görünür alana kaydırır. */
  const playFrom = useCallback(
    (seconds: number) => {
      wanted.current = { seconds, play: true };
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      // Üst öğe video kutusudur (VideoBox); "nearest", kutu zaten görünüyorsa kaydırmaz
      hostRef.current?.parentElement?.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
      if (!playerRef.current) return;
      starting.current = true;
      playerRef.current.loadVideoById({ videoId, startSeconds: seconds });
    },
    [videoId],
  );

  /** Oynatmadan o ana getirir, oynayan videoyu durdurur. null ise video olduğu yerde durur. */
  const hold = useCallback(
    (target: number | null) => {
      const seconds = target ?? wanted.current.seconds;
      wanted.current = { seconds, play: false };
      const player = playerRef.current;
      if (!player) return;
      const opened = !starting.current && [PLAYING, PAUSED, BUFFERING].includes(player.getPlayerState());
      if (opened) {
        // seekTo duraklatılmış videoyu oynatmaz: kapak resmi yerine o anın karesi görünür
        player.pauseVideo();
        if (target !== null) player.seekTo(target, true);
      } else {
        // Hiç oynamamış videoda seekTo oynatmayı başlatır; cueVideoById yalnızca hazırlar
        player.cueVideoById({ videoId, startSeconds: seconds });
      }
      starting.current = false;
    },
    [videoId],
  );

  const togglePlay = () => (playing ? playerRef.current?.pauseVideo() : playerRef.current?.playVideo());
  return { hostRef, status, playing, hold, playFrom, togglePlay };
}

export type YouTubePlayer = ReturnType<typeof useYouTubePlayer>;
