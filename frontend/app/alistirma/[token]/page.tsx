import type { Metadata } from "next";
import PracticeScreen from "../practice-screen";

export const metadata: Metadata = { title: "Alıştırma" };

export default async function PracticePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <PracticeScreen key={token} token={token} />;
}
