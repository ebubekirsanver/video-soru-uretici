import { formatTimestamp, youtubeTimeUrl } from "@/lib/format";
import ui from "./ui.module.css";
import type { YouTubePlayer } from "./youtube-player";

interface Props {
  player: YouTubePlayer;
  videoId: string;
  seconds: number | null;
  note?: string; // oynatıcı açılamadığında eklenen cümle
}

/** Oynatıcının yeri. Üstüne içerik konmaz; video açılamazsa yerine YouTube bağlantısı çıkar. */
export default function VideoBox({ player: { hostRef, status }, videoId, seconds, note }: Props) {
  const unavailable = status === "blocked" || status === "failed";
  return (
    <div className={ui.videoBox}>
      <div ref={hostRef} className={ui.player} hidden={unavailable} />
      {unavailable && (
        <div className={ui.videoFallback} role="status">
          <p>
            {status === "blocked"
              ? "Bu video burada oynatılamıyor: sahibi başka sitelerde oynatmaya izin vermemiş ya da video kaldırılmış olabilir."
              : "Video oynatıcısı yüklenemedi."}
            {note && ` ${note}`}
          </p>
          <a href={youtubeTimeUrl(videoId, seconds ?? 0)} target="_blank" rel="noopener noreferrer">
            YouTube&apos;da aç{seconds !== null && ` (${formatTimestamp(seconds)})`}
          </a>
        </div>
      )}
    </div>
  );
}
