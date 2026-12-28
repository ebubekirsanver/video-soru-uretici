import type { NextConfig } from "next";

// Paylaşım modu (docs/paylasim.md): paylas.ps1 SHARE_MODE=true verir. Değer derlemede sabitlenir;
// normal çalıştırmada (npm run dev) aşağıdaki hiçbir ek ayar geçerli değildir.
const shareMode = process.env.SHARE_MODE === "true";
const BACKEND = "http://127.0.0.1:8000";

// Dışarıya açık backend yolları yalnızca bunlardır; ötekiler (/docs, /api/questions gibi) Next.js'te 404 olur.
// Aynı liste backend/app/share.py içinde de denetlenir.
const SHARED_PATHS = ["/api/access", "/api/jobs", "/api/videos", "/api/sets", "/api/practice"];

const SECURITY_HEADERS = [
  { key: "X-Robots-Tag", value: "noindex, nofollow" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  // YouTube oynatıcısı kaynak adresi ister; "no-referrer" onu bozar
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Betik ve çerçeve kaynakları sınırlanmaz: YouTube oynatıcısı ve Next.js'in satır içi betikleri çalışsın
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Görsel iyileştirme kullanılmıyor; adresi (/_next/image) dışarıya açık kalmasın diye kapalı, 404 döner
  images: { unoptimized: true },
  env: { NEXT_PUBLIC_SHARE_MODE: shareMode ? "true" : "false" },
  ...(shareMode && {
    distDir: ".next-paylasim", // geliştirme sunucusunun .next klasörüne dokunmasın
    poweredByHeader: false,
    rewrites: async () => [
      { source: "/health", destination: `${BACKEND}/health` },
      ...SHARED_PATHS.flatMap((path) => [
        { source: path, destination: `${BACKEND}${path}` },
        { source: `${path}/:rest*`, destination: `${BACKEND}${path}/:rest*` },
      ]),
    ],
    headers: async () => [{ source: "/:path*", headers: SECURITY_HEADERS }],
  }),
};

export default nextConfig;
