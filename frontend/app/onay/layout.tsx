import type { Metadata } from "next";
import { Schibsted_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import styles from "./onay.module.css";

// Yalnızca onay ekranında; latin-ext ş, ğ, ı ve İ için gerekli
const font = Schibsted_Grotesk({ subsets: ["latin", "latin-ext"], display: "swap" });

export const metadata: Metadata = { title: "Öğretmen onayı | Video Soru Üretici" };

export default function ReviewLayout({ children }: { children: ReactNode }) {
  return <div className={`${styles.root} ${font.className}`}>{children}</div>;
}
