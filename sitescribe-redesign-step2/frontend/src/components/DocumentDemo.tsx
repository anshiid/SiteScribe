import { useEffect, useRef, useState, type CSSProperties } from "react";

type Key = "site" | "permit" | "steel";

function delay(value: string): CSSProperties {
  return { "--d": value } as CSSProperties;
}

/**
 * The landing page hero: a meeting note being read. Phrases are marked, suggestions come out of
 * them, and hovering a suggestion lights up the sentence it came from. The sheet tilts with the
 * pointer on devices that have one.
 */
export function DocumentDemo() {
  const stage = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState<Key | null>(null);

  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    let nx = 0;
    let ny = 0;
    const apply = () => {
      raf = 0;
      el.style.setProperty("--mx", nx.toFixed(3));
      el.style.setProperty("--my", ny.toFixed(3));
    };
    const onMove = (event: PointerEvent) => {
      nx = (event.clientX / window.innerWidth) * 2 - 1;
      ny = (event.clientY / window.innerHeight) * 2 - 1;
      if (!raf) raf = requestAnimationFrame(apply);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);

  const mark = (key: Key, text: string, d: string) => (
    <span className={`mark${active === key ? " is-active" : ""}`} style={delay(d)}>
      {text}
    </span>
  );

  const chip = (key: Key, cls: string, kind: "task" | "risk", title: string, meta: string, d: string, ok?: string) => (
    <li className={`chip-slot ${cls}`}>
      <button
        type="button"
        className={`chip is-${kind}`}
        style={delay(d)}
        onMouseEnter={() => setActive(key)}
        onMouseLeave={() => setActive(null)}
        onFocus={() => setActive(key)}
        onBlur={() => setActive(null)}
      >
        <span className="chip-kind">{kind === "task" ? "Task" : "Risk"}</span>
        <strong>{title}</strong>
        <span className="chip-meta">{meta}</span>
        <span className="chip-state" style={ok ? ({ "--ok": ok } as CSSProperties) : undefined}>
          <span className="s-sug">{ok ? "Suggested" : "Needs review"}</span>
          {ok ? <span className="s-ok">Confirmed</span> : null}
        </span>
      </button>
    </li>
  );

  return (
    <div className="doc-stage" ref={stage} role="group" aria-label="Example: SiteScribe reading a meeting note">
      <div className="doc-back" aria-hidden="true" />
      <article className="doc-sheet">
        <header className="doc-head">
          <span>kickoff_meeting_2026-11-02.txt</span>
          <span>Page 1</span>
        </header>
        <p>Kickoff, 2 November. Present: Ahmed, Sara, Lina and Omar.</p>
        <p>{mark("permit", "Ahmed will submit the building permit application by 13 November 2026", "0.3s")}.</p>
        <p>
          {mark("site", "Sara will complete the site survey by 9 November 2026", "0.9s")}, then start excavation.
        </p>
        <p>
          Lina is chasing the steel supplier.{" "}
          {mark("steel", "If the supplier slips, the steel delivery is at risk", "1.5s")}.
        </p>
      </article>
      <ul className="doc-chips">
        {chip("permit", "c1", "task", "Submit the building permit", "Ahmed Khan, due 13 Nov", "1.0s", "3.0s")}
        {chip("site", "c2", "task", "Complete the site survey", "Sara Ali, due 9 Nov", "1.6s", "3.6s")}
        {chip("steel", "c3", "risk", "Steel delivery may slip", "Lina Haddad", "2.2s")}
      </ul>
    </div>
  );
}
