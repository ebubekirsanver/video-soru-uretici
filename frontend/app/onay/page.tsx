import type { Metadata } from "next";
import AppHeader from "@/components/app-header";
import ui from "@/components/ui.module.css";
import SetList from "./set-list";

export const metadata: Metadata = { title: "Öğretmen onayı" };

export default function ReviewListPage() {
  return (
    <>
      <div className={ui.topBar}>
        <AppHeader current="review" />
      </div>
      <main className={ui.plainMain}>
        <h1 className={ui.pageTitle}>Soru setleri</h1>
        <SetList />
      </main>
    </>
  );
}
