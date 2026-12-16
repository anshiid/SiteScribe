import { useEffect, useRef, useState } from "react";
import {
  LOCKUP_HEIGHT,
  LOCKUP_WIDTH,
  LOGO_COLORS,
  MARK,
  RIBBON,
  WORD,
  WORD_X,
  WORD_Y,
} from "./logoShapes";

const SEEN_KEY = "sitescribe-intro-seen";
const HOLD_MS = 3600; // the curtain starts to lift
const LEAVE_MS = 800; // the lift takes this long

type Phase = "play" | "leave" | "done";

let playedThisPageLoad = false;

function shouldPlay(): boolean {
  if (playedThisPageLoad) return false;
  if (typeof window === "undefined") return false;
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return false;
  try {
    return !window.sessionStorage.getItem(SEEN_KEY);
  } catch {
    return true;
  }
}

/**
 * Opening animation: the SiteScribe mark draws itself, then the name settles in.
 * Plays once per browser session, can be skipped, and is not shown to people who
 * have asked their system to reduce motion.
 */
export function Intro({ onLeave }: { onLeave?: () => void }) {
  const [phase, setPhase] = useState<Phase>(() => (shouldPlay() ? "play" : "done"));
  const skipButton = useRef<HTMLButtonElement>(null);
  const leaveCallback = useRef(onLeave);
  leaveCallback.current = onLeave;

  useEffect(() => {
    if (phase !== "play") leaveCallback.current?.();
  }, [phase]);

  useEffect(() => {
    if (phase === "done") return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [phase]);

  useEffect(() => {
    if (phase === "play") {
      skipButton.current?.focus({ preventScroll: true });
      const timer = window.setTimeout(() => setPhase("leave"), HOLD_MS);
      return () => window.clearTimeout(timer);
    }
    if (phase === "leave") {
      const timer = window.setTimeout(() => setPhase("done"), LEAVE_MS);
      return () => window.clearTimeout(timer);
    }
    playedThisPageLoad = true;
    try {
      window.sessionStorage.setItem(SEEN_KEY, "1");
    } catch {
      /* storage can be blocked; the page-load flag above still prevents a replay */
    }
    return undefined;
  }, [phase]);

  useEffect(() => {
    if (phase !== "play") return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setPhase("leave");
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phase]);

  if (phase === "done") return null;

  const skip = () => setPhase((current) => (current === "play" ? "leave" : current));
  const shape = (role: string) => MARK.shapes.find((item) => item.role === role);
  const fill = (role: string) => LOGO_COLORS[shape(role)?.color ?? "ink"];
  const path = (role: string, className: string, delay: number, extra: Record<string, string> = {}) => (
    <path
      key={role}
      className={className}
      d={shape(role)?.d}
      fill={fill(role)}
      fillRule="evenodd"
      style={{ animationDelay: `${delay}s` }}
      {...extra}
    />
  );

  return (
    <div className={`intro is-${phase}`} role="presentation" onClick={skip}>
      <svg
        className="intro-logo"
        viewBox={`0 0 ${LOCKUP_WIDTH} ${LOCKUP_HEIGHT}`}
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <mask id="intro-ribbon" maskUnits="userSpaceOnUse" x="0" y="0" width={MARK.width} height={MARK.height}>
            <path
              className="intro-ribbon"
              d={RIBBON.d}
              pathLength={1}
              fill="none"
              stroke="#fff"
              strokeWidth={RIBBON.width}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </mask>
        </defs>
        <g>
          {path("teal-high", "i-rise", 0.15)}
          {path("teal-low", "i-rise", 0.3)}
          {path("ink-s", "i-ink", 0, { mask: "url(#intro-ribbon)" })}
          {path("grey-shadow", "i-pop-x", 1.35)}
          {path("grey-bar", "i-pop-x", 1.3)}
          {path("ink-bar", "i-pop-x", 1.2)}
          {path("gold-fold", "i-fold", 1.5)}
          {path("gold-spark", "i-spark", 1.8)}
        </g>
        <g transform={`translate(${WORD_X} ${WORD_Y})`}>
          {WORD.shapes.map((item, index) => (
            <path
              key={index}
              className={item.role === "spark" ? "i-spark i-spark-word" : "i-letter"}
              d={item.d}
              fill={LOGO_COLORS[item.color]}
              fillRule="evenodd"
              style={{ animationDelay: `${item.role === "spark" ? 2.75 : 2 + index * 0.06}s` }}
            />
          ))}
        </g>
      </svg>
      <button ref={skipButton} type="button" className="intro-skip" onClick={skip}>
        Skip intro
      </button>
    </div>
  );
}
