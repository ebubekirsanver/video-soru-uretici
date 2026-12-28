import type { Metadata } from "next";
import VideoScreen from "../video-screen";

export const metadata: Metadata = { title: "Özet ve soru üretimi" };

export default async function VideoPage({ params }: { params: Promise<{ videoId: string }> }) {
  const { videoId } = await params;
  return <VideoScreen key={videoId} videoId={videoId} />;
}
