"use client";

// YouTube IFrame Player API sarmalayıcısı: https://developers.google.com/youtube/iframe_api_reference
import { useCallback, useEffect, useRef, useState } from "react";

interface YTPlayer {
  cueVideoById(options: { videoId: string; startSeconds: number }): void;
  playVideo(): void;
  pauseVideo(): void;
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

/** `seconds` değişince video o saniyeye hazırlanır, kendiliğinden oynamaz. null ise video olduğu yerde kalır. */
export function useYouTubePlayer(videoId: string, seconds: number | null) {
  const hostRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<YTPlayer | null>(null); // yalnızca hazır olduktan sonra dolu
  const secondsRef = useRef(seconds);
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
          playerVars: { start: Math.floor(secondsRef.current ?? 0), playsinline: 1, rel: 0, origin: window.location.origin },
          events: {
            onReady: () => {
              if (closed) return;
              playerRef.current = created;
              // Yükleme sürerken başka soru seçilmiş olabilir
              created?.cueVideoById({ videoId, startSeconds: secondsRef.current ?? 0 });
              setStatus((s) => (s === "blocked" ? s : "ready"));
            },
            onStateChange: (event: { data: number }) => !closed && setPlaying(event.data === PLAYING),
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

  const cue = useCallback(
    (at: number | null) => {
      secondsRef.current = at;
      // seekTo, oynayan ya da hiç başlamamış videoyu oynatır; cueVideoById yalnızca hazırlar
      if (at !== null) playerRef.current?.cueVideoById({ videoId, startSeconds: at });
    },
    [videoId],
  );

  useEffect(() => cue(seconds), [cue, seconds]);

  const togglePlay = () => (playing ? playerRef.current?.pauseVideo() : playerRef.current?.playVideo());
  return { hostRef, status, playing, cue, togglePlay };
}
