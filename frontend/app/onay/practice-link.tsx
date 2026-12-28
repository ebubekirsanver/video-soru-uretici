"use client";

import { useRef, useState } from "react";
import ErrorBox from "@/components/error-box";
import ui from "@/components/ui.module.css";
import { createPractice, describeError } from "@/lib/api";
import { SHARE_MODE } from "@/lib/config";
import styles from "./onay.module.css";

interface Props {
  setId: string;
  initialToken: string | null;
  approved: number;
  pending: number;
}

/** Öğrenci bağlantısı: en az bir onaylı soru varken oluşturulur, sonra adres hep aynı kalır. */
export default function PracticeLink({ setId, initialToken, approved, pending }: Props) {
  const [token, setToken] = useState(initialToken);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");
  const inputRef = useRef<HTMLInputElement>(null);

  if (!token && approved === 0) return null;

  async function create() {
    setBusy(true);
    setError(null);
    try {
      setToken((await createPractice(setId)).practice_token);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const address = token ? `${window.location.origin}/alistirma/${token}` : "";

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(address);
      setCopy("done");
    } catch {
      setCopy("failed");
      inputRef.current?.select(); // kullanıcı kendisi kopyalayabilsin
    }
  }

  return (
    <section className={styles.publish} aria-labelledby="publish-title">
      <h2 id="publish-title">Öğrenci bağlantısı</h2>
      {token ? (
        <>
          <div className={styles.address}>
            <input ref={inputRef} readOnly value={address} aria-label="Alıştırma adresi" onFocus={(e) => e.target.select()} />
            <button type="button" className={ui.smallButton} onClick={copyAddress}>
              Kopyala
            </button>
          </div>
          <p role="status">
            {copy === "done" && "Adres kopyalandı."}
            {copy === "failed" && "Adres kopyalanamadı. Kutudaki adresi seçip kendiniz kopyalayın."}
          </p>
          <p>{SHARE_MODE ? "Bu adres deneme açık kaldığı sürece çalışır." : "Bu adres şimdilik yalnızca bu bilgisayarda açılır."}</p>
        </>
      ) : (
        <button type="button" className={ui.smallButton} disabled={busy} onClick={create}>
          {busy ? "Oluşturuluyor..." : "Öğrenci bağlantısı oluştur"}
        </button>
      )}
      {approved === 0 ? (
        <p>Onaylı soru kalmadı; öğrenci bu adreste soru görmez.</p>
      ) : (
        pending > 0 && <p>Öğrenci yalnızca onaylananları görür.</p>
      )}
      {error !== null && <ErrorBox {...describeError(error)} />}
    </section>
  );
}
