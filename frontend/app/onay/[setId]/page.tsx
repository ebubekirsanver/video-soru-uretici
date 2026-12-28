import ReviewScreen from "../review-screen";

export default async function ReviewPage({ params }: { params: Promise<{ setId: string }> }) {
  const { setId } = await params;
  return <ReviewScreen key={setId} setId={setId} />;
}
