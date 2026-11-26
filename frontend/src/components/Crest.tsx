/** Brand mark: a rising median line inside a rotating gilded ring. */
export function Crest() {
  return (
    <svg className="crest" viewBox="0 0 64 64" aria-hidden="true">
      <defs>
        <linearGradient id="crest-gold" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#f5dc93" />
          <stop offset="0.5" stopColor="#d9b45a" />
          <stop offset="1" stopColor="#9b7a2f" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="30" fill="#141024" stroke="url(#crest-gold)" strokeWidth="1.5" />
      <g className="ring">
        <circle cx="32" cy="32" r="25" fill="none" stroke="url(#crest-gold)" strokeWidth="0.8" strokeDasharray="1 3.2" />
      </g>
      <path d="M16 44 C 26 42, 34 36, 48 20 L 48 30 C 38 40, 28 45, 16 44 Z" fill="#d9b45a" opacity="0.3" />
      <path d="M16 44 C 27 42, 36 34, 48 22" fill="none" stroke="url(#crest-gold)" strokeWidth="3" strokeLinecap="round" />
      <circle cx="48" cy="22" r="3" fill="#fff6d6" />
    </svg>
  );
}
