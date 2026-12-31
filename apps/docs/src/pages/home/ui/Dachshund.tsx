/** How much longer than in the logo the dog is, in units of the logo. The name has to fit on its side. */
const STRETCH = 56;
const OUTLINE = 0.36;

/** The shapes of the logo with the head and the front leg moved to the right, and with smoother joints for this size. */
function Shape({ outline = 0 }: { outline?: number }) {
  return (
    <g strokeWidth={outline * 2}>
      <g transform="translate(5.7 16.7)">
        <path d="M0 0C-1.6-1.6-2.1-4.2-1.8-6.2" fill="none" strokeWidth={2 + outline * 2} className="tail" />
      </g>
      <rect x="3.6" y="14.6" width={18.6 + STRETCH} height="7" rx="3.3" />
      <rect x="3.6" y="17" width="4.4" height="7" rx="1.2" />
      <g transform={`translate(${STRETCH})`}>
        <rect x="18.2" y="17" width="4.4" height="7" rx="1.2" />
        <rect x="16.6" y="9" width="7" height="12.6" rx="3" />
        <path d="M20.79 13.68A4.3 4.3 0 1 1 23.41 6.33L27.26 10.12A1.8 1.8 0 0 1 26.16 13.19Z" />
      </g>
    </g>
  );
}

/** The dachshund of the logo as a train: as long as the page, with the name on its side. */
export function Dachshund({ className }: { className?: string }) {
  return (
    <svg
      viewBox={`2.3 4.6 ${26.7 + STRETCH} ${19.4 + OUTLINE}`}
      role="img"
      aria-label="datenstrecke"
      strokeLinejoin="round"
      strokeLinecap="round"
      className={className}
    >
      <g transform="translate(.7 .7)" className="fill-(--shade) stroke-(--shade)">
        <Shape outline={OUTLINE} />
      </g>
      <g className="fill-ink stroke-ink">
        <Shape outline={OUTLINE} />
      </g>
      <g className="fill-main stroke-main">
        <Shape />
      </g>
      <text
        x={10.2 + STRETCH / 2}
        y="20.9"
        textAnchor="middle"
        fontSize="8"
        letterSpacing="-.03em"
        className="fill-ink font-extrabold"
      >
        datenstrecke
      </text>
      <g transform={`translate(${STRETCH})`} className="fill-ink">
        <path
          d="M18 6.4C20 6.2 20.9 8.2 20.6 11C20.3 13.9 19.2 15.8 17.4 15.8C15.4 15.8 14.9 13.6 15.3 11C15.7 8.4 16.6 6.5 18 6.4Z"
          strokeWidth={OUTLINE}
          className="fill-white stroke-ink"
        />
        <circle cx="22.8" cy="9.1" r="1" />
        <circle cx="26.8" cy="10.8" r="1.4" />
      </g>
    </svg>
  );
}
