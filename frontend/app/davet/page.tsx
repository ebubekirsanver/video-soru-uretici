import type { Metadata } from "next";
import { notFound } from "next/navigation";
import ui from "@/components/ui.module.css";
import { SHARE_MODE } from "@/lib/config";
import InviteScreen from "./invite-screen";

export const metadata: Metadata = { title: "Davet" };

export default function InvitePage() {
  if (!SHARE_MODE) notFound();
  return (
    <main className={ui.plainMain}>
      <h1 className={ui.pageTitle}>Video Soru Üretici</h1>
      <InviteScreen />
    </main>
  );
}
