import type { Role } from "../api";

type Variant = "hero" | Role;

const INK = "#2A3032";
const SHEET = "#F7F5EE";
const TEAL = "#37686D";
const GOLD = "#FAC23C";
const SKY = "#DAD6C9";

// x, y, width, height of the background buildings. The ground is at y = 300.
const SKYLINE: [number, number, number, number][] = [
  [30, 180, 64, 120],
  [104, 140, 56, 160],
  [170, 210, 76, 90],
  [560, 160, 70, 140],
  [640, 120, 84, 180],
  [734, 200, 50, 100],
];

const LABELS: Record<Variant, string> = {
  hero: "A tower rising floor by floor beside a crane",
  admin: "A site office with a flag beside a tower under construction",
  manager: "A crane lifting material beside a tower under construction",
  member: "A hard hat in front of a scaffolded tower",
};

const LIT: Record<Variant, number> = { hero: 8, manager: 7, member: 5, admin: 6 };

// A four-point star with concave sides, the same shape as the sparkle in the logo.
function star(cx: number, cy: number, r: number): string {
  const k = 0.14 * r;
  return (
    `M${cx} ${cy - r}Q${cx + k} ${cy - k} ${cx + r} ${cy}Q${cx + k} ${cy + k} ${cx} ${cy + r}` +
    `Q${cx - k} ${cy + k} ${cx - r} ${cy}Q${cx - k} ${cy - k} ${cx} ${cy - r}Z`
  );
}

function Tower({ x, width, floors, lit }: { x: number; width: number; floors: number; lit: number }) {
  const height = 20;
  const gap = (width - 42) / 2;
  return (
    <g>
      {Array.from({ length: floors }, (_, i) => {
        const y = 300 - height * (i + 1);
        const isLit = i < lit;
        const building = i === lit;
        return (
          <g key={i} className="floor" style={{ animationDelay: `${i * 110}ms` }}>
            <rect
              x={x}
              y={y}
              width={width}
              height={height}
              fill={isLit ? TEAL : "none"}
              stroke={building ? GOLD : INK}
              strokeOpacity={isLit || building ? 1 : 0.45}
              strokeWidth={building ? 3 : 1.5}
              strokeDasharray={isLit ? undefined : "5 4"}
            />
            {isLit
              ? [0, 1, 2].map((k) => (
                  <rect key={k} x={x + 14 + k * gap} y={y + 6} width={14} height={8} fill={SHEET} />
                ))
              : null}
          </g>
        );
      })}
    </g>
  );
}

function Crane({ x }: { x: number }) {
  const bracing = Array.from({ length: 11 }, (_, i) => `${x + (i % 2 ? 8 : 0)},${300 - i * 26}`).join(" ");
  return (
    <g>
      <rect x={x} y={8} width={8} height={292} fill={GOLD} />
      <polyline points={bracing} fill="none" stroke={INK} strokeWidth="1" opacity="0.55" />
      <rect x={x - 130} y={40} width={210} height={7} fill={GOLD} />
      <line x1={x + 4} y1={8} x2={x - 110} y2={40} stroke={GOLD} strokeWidth="2" />
      <line x1={x + 4} y1={8} x2={x + 74} y2={40} stroke={GOLD} strokeWidth="2" />
      <rect x={x + 62} y={47} width={22} height={16} fill={INK} />
      <rect x={x - 6} y={24} width={22} height={16} rx={2} fill={SHEET} stroke={INK} strokeWidth="1.5" />
      <g className="hook">
        <line x1={x - 100} y1={47} x2={x - 100} y2={80} stroke={INK} strokeWidth="1.5" />
        <rect x={x - 106} y={80} width={12} height={10} fill={INK} />
      </g>
    </g>
  );
}

function Office({ x }: { x: number }) {
  return (
    <g>
      <rect x={x} y={236} width={120} height={64} fill={SHEET} stroke={INK} strokeWidth="1.5" />
      <rect x={x - 6} y={228} width={132} height={10} fill={GOLD} />
      <rect x={x + 14} y={252} width={22} height={18} fill={TEAL} />
      <rect x={x + 44} y={252} width={22} height={18} fill={TEAL} />
      <rect x={x + 84} y={260} width={22} height={40} fill={INK} />
      <line x1={x - 14} y1={190} x2={x - 14} y2={300} stroke={INK} strokeWidth="2.5" />
      <polygon points={`${x - 14},190 ${x + 22},201 ${x - 14},213`} fill={GOLD} />
    </g>
  );
}

function Scaffold({ x, width }: { x: number; width: number }) {
  return (
    <g stroke={INK} strokeWidth="2" opacity="0.75">
      <line x1={x - 10} y1={90} x2={x - 10} y2={300} />
      <line x1={x + width + 10} y1={90} x2={x + width + 10} y2={300} />
      {[120, 160, 200, 240, 280].map((y) => (
        <line key={y} x1={x - 10} y1={y} x2={x + width + 10} y2={y} />
      ))}
    </g>
  );
}

function HardHat({ x }: { x: number }) {
  return (
    <g>
      <path d={`M${x},300 A30,30 0 0 1 ${x + 60},300 Z`} fill={GOLD} stroke={INK} strokeWidth="2" />
      <rect x={x - 8} y={296} width={76} height={8} rx={4} fill={INK} />
      <rect x={x + 26} y={270} width={8} height={26} fill={INK} />
    </g>
  );
}

export function SiteScene({ variant, className }: { variant: Variant; className?: string }) {
  const lit = LIT[variant];
  return (
    <svg className={className} viewBox="0 0 800 340" role="img" aria-label={LABELS[variant]}>
      <defs>
        <pattern id="ss-hazard" width="20" height="10" patternUnits="userSpaceOnUse">
          <rect width="20" height="10" fill={INK} />
          <polygon points="10,0 20,0 10,10 0,10" fill={GOLD} />
        </pattern>
      </defs>
      <path d={star(660, 92, 48)} fill={GOLD} />
      <path d={star(738, 170, 14)} fill={GOLD} />
      {SKYLINE.map(([x, y, w, h], index) => {
        const cols = Math.floor((w - 12) / 14);
        const rows = Math.floor((h - 14) / 20);
        return (
          <g key={index}>
            <rect x={x} y={y} width={w} height={h} fill={SKY} />
            {Array.from({ length: rows * cols }, (_, n) => {
              const r = Math.floor(n / cols);
              const c = n % cols;
              const warm = (r * 7 + c * 3 + index) % 11 === 0;
              return (
                <rect
                  key={n}
                  x={x + 8 + c * 14}
                  y={y + 10 + r * 20}
                  width={7}
                  height={9}
                  fill={warm ? GOLD : INK}
                  opacity={warm ? 0.95 : 0.14}
                />
              );
            })}
          </g>
        );
      })}
      <rect x="0" y="300" width="800" height="40" fill={INK} />
      <rect x="0" y="300" width="800" height="10" fill="url(#ss-hazard)" />
      {variant === "hero" || variant === "manager" ? (
        <>
          <Tower x={320} width={100} floors={10} lit={lit} />
          <Crane x={452} />
        </>
      ) : null}
      {variant === "admin" ? (
        <>
          <Office x={300} />
          <Tower x={470} width={80} floors={10} lit={lit} />
        </>
      ) : null}
      {variant === "member" ? (
        <>
          <Tower x={330} width={100} floors={10} lit={lit} />
          <Scaffold x={330} width={100} />
          <HardHat x={480} />
        </>
      ) : null}
    </svg>
  );
}
