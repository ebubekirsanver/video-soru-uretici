"use client";

import Link from "next/link";
import ErrorBox from "@/components/error-box";
import SetItems from "@/components/set-items";
import { useLoad } from "@/components/use-load";
import { describeError, getSets } from "@/lib/api";

export default function SetList() {
  const { state, retry } = useLoad(getSets);
  if (state.phase === "loading") return <p role="status">Setler yükleniyor...</p>;
  if (state.phase === "error") return <ErrorBox {...describeError(state.error)} onRetry={retry} />;
  if (state.data.length === 0) {
    return (
      <p>
        Henüz soru seti yok. <Link href="/">Videolar</Link> sayfasında bir videonun özetini çıkarıp soru üretin.
      </p>
    );
  }
  return <SetItems sets={state.data} showTitle />;
}
