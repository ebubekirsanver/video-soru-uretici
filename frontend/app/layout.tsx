import type { Metadata } from "next";
import { Schibsted_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

// latin-ext: ş, ğ, ı ve İ için gerekli
const font = Schibsted_Grotesk({ subsets: ["latin", "latin-ext"], display: "swap" });

export const metadata: Metadata = {
  title: { default: "Video Soru Üretici", template: "%s | Video Soru Üretici" },
  description: "YouTube ders videolarından doğrulanabilir alıştırma soruları",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="tr">
      <body className={font.className}>{children}</body>
    </html>
  );
}
