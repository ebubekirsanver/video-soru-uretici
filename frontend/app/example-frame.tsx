/** Ana sayfadaki örneğin temsilî video karesi (docs/tasarim/AnaVideo.dc.html). Gerçek video değildir. */
export default function ExampleFrame({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 736 414" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Örnek video karesi: okyanus tabanında hidrotermal bacalar">
    <defs>
    <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#0B3B4C"/><stop offset="1" stopColor="#041820"/></linearGradient>
    <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="11"/></filter>
    </defs>
    <rect width="736" height="414" fill="url(#sea)"/>
    <g fill="#7E9AA3" opacity="0.62" filter="url(#soft)">
    <ellipse cx="258" cy="168" rx="20" ry="32"/><ellipse cx="272" cy="116" rx="34" ry="38"/><ellipse cx="300" cy="58" rx="54" ry="40"/><ellipse cx="342" cy="8" rx="78" ry="34"/>
    <ellipse cx="452" cy="212" rx="15" ry="26"/><ellipse cx="464" cy="166" rx="26" ry="32"/><ellipse cx="490" cy="112" rx="40" ry="36"/><ellipse cx="528" cy="58" rx="54" ry="34"/>
    </g>
    <path d="M0 330 C90 300 150 322 214 312 C320 296 400 326 500 310 C600 296 670 318 736 304 V414 H0Z" fill="#0A2A33"/>
    <path d="M214 350 L230 262 L238 256 L242 196 L252 190 L268 191 L274 214 L272 250 L286 268 L292 306 L312 352Z" fill="#23383D"/>
    <path d="M252 190 L268 191 L274 214 L272 250 L286 268 L292 306 L312 352 L276 352 L262 262Z" fill="#17272B"/>
    <path d="M418 352 L432 284 L440 278 L444 238 L460 238 L466 276 L476 292 L488 352Z" fill="#23383D"/>
    <path d="M460 238 L466 276 L476 292 L488 352 L462 352 L452 288Z" fill="#17272B"/>
    <path d="M0 372 C120 340 210 362 330 350 C450 338 590 366 736 344 V414 H0Z" fill="#06191F"/>
    <g stroke="#D8D2C4" strokeWidth="5" strokeLinecap="round"><path d="M336 356 L332 322"/><path d="M350 356 L352 312"/><path d="M364 356 L372 326"/><path d="M180 362 L174 334"/><path d="M194 362 L196 326"/></g>
    <g stroke="#D9503F" strokeWidth="7" strokeLinecap="round"><path d="M332 322 L330 312"/><path d="M352 312 L353 301"/><path d="M372 326 L375 316"/><path d="M174 334 L172 324"/><path d="M196 326 L197 315"/></g>
    </svg>
  );
}
