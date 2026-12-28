"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import { ApiError, describeError, openAccess } from "@/lib/api";

/** Davet kodu adresin # sonrasındadır: sunucuya adresle gitmez, okunur okunmaz adres çubuğundan silinir. */
export default function InviteScreen() {
  const router = useRouter();
  const codeRef = useRef<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const enter = useCallback(async () => {
    setError(null);
    try {
      if (!codeRef.current) throw new ApiError("no_access", 401, null);
      await openAccess(codeRef.current);
      router.replace("/");
    } catch (err) {
      setError(err);
    }
  }, [router]);

  useEffect(() => {
    if (codeRef.current === null) {
      codeRef.current = window.location.hash.slice(1);
      window.history.replaceState(null, "", window.location.pathname);
    }
    enter();
  }, [enter]);

  if (error === null) return <p role="status">Davet bağlantısı açılıyor...</p>;
  const wrongCode = error instanceof ApiError && error.kind === "no_access"; // yeniden denemek işe yaramaz
  return <ErrorBox {...describeError(error)} onRetry={wrongCode ? undefined : enter} />;
}
