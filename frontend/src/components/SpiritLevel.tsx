import type { CSSProperties } from "react";

interface Props {
  score: number | null;
  status: string;
  size?: "sm" | "lg";
}

const LABELS: Record<string, string> = {
  green: "on track",
  amber: "at risk",
  red: "off track",
  no_data: "no data yet",
};

// A spirit level: the bubble rests between the marks when the project is on track
// and drifts to the side as the health score falls.
export function SpiritLevel({ score, status, size = "sm" }: Props) {
  const clamped = score === null ? 100 : Math.max(0, Math.min(100, score));
  const drift = ((100 - clamped) / 100) * 40;
  const style = { "--drift": `${drift}%` } as CSSProperties;
  return (
    <div
      className={`level level-${size} level-${status}`}
      style={style}
      role="img"
      aria-label={`Project level: ${LABELS[status] ?? status}`}
    >
      <div className="level-tube" />
      <span className="level-bubble" />
    </div>
  );
}
