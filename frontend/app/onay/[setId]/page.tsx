import type { Metadata } from "next";
import ReviewScreen from "../review-screen";

export const metadata: Metadata = { title: "Öğretmen onayı" };

export default async function ReviewPage({ params }: { params: Promise<{ setId: string }> }) {
  const { setId } = await params;
  return <ReviewScreen key={setId} setId={setId} />;
}
