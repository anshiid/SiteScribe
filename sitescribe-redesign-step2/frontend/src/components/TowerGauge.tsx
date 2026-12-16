const LABELS: Record<string, string> = {
  green: "on track",
  amber: "at risk",
  red: "off track",
  no_data: "no data yet",
};

const INK = "#2A3032";
const TEAL = "#37686D";
const GOLD = "#FAC23C";
const RED = "#B5412C";

// A tower under construction. Each finished floor is ten points of health.
// When the project is at risk, the top finished floors change colour.
export function TowerGauge({ score, status }: { score: number | null; status: string }) {
  const lit = score === null ? 0 : Math.max(0, Math.min(10, Math.round(score / 10)));
  const hot = status === "red" ? 2 : status === "amber" ? 1 : 0;
  const hotColor = status === "red" ? RED : GOLD;
  const text = score === null ? "no score yet" : `${score} out of 100`;
  return (
    <svg
      className="gauge"
      viewBox="0 0 44 110"
      width="44"
      height="110"
      role="img"
      aria-label={`Project health: ${text}, ${LABELS[status] ?? status}`}
    >
      <line x1="22" y1="1" x2="22" y2="14" stroke={INK} strokeWidth="2" />
      {Array.from({ length: 10 }, (_, i) => {
        const isLit = i < lit;
        const warm = isLit && i >= lit - hot;
        return (
          <rect
            key={i}
            className="gauge-floor"
            style={{ animationDelay: `${i * 45}ms` }}
            x="6"
            y={103 - (i + 1) * 9}
            width="32"
            height="8"
            rx="1.5"
            fill={isLit ? (warm ? hotColor : TEAL) : "none"}
            stroke={INK}
            strokeWidth="1.5"
            strokeOpacity={isLit ? 1 : 0.4}
            strokeDasharray={isLit ? undefined : "3 2"}
          />
        );
      })}
      <rect x="2" y="103" width="40" height="3" fill={INK} />
    </svg>
  );
}
