/** The signature band: a zari temple border, drawn in SVG so it tiles at any width. */
export function WovenBorder({
  ground = "#2a0b0e",
  zari = "#b8913a",
  accent = "#8e1f2d",
  className = "",
}: {
  ground?: string;
  zari?: string;
  accent?: string;
  className?: string;
}) {
  const id = `wb-${ground.slice(1)}-${zari.slice(1)}-${accent.slice(1)}`;
  return (
    <svg className={`block h-7 w-full ${className}`} aria-hidden="true" preserveAspectRatio="none">
      <defs>
        <pattern id={id} width="28" height="28" patternUnits="userSpaceOnUse">
          <rect width="28" height="28" fill={ground} />
          <rect y="3" width="28" height="2" fill={zari} />
          <rect y="23" width="28" height="2" fill={zari} />
          <path d="M0 7 L14 7 L7 19 Z" fill={zari} />
          <path d="M14 7 L28 7 L21 19 Z" fill={accent} />
          <circle cx="14" cy="18" r="1.6" fill={zari} />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
