import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

export interface SectionItem {
  key: string;
  label: string;
  to: string;
  badge?: number;
}

/** One button showing the current section; opens a list of the others (a bottom sheet on phones). */
export function SectionMenu({ items, current }: { items: SectionItem[]; current: string }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const active = items.find((item) => item.key === current);
  const waiting = items.find((item) => item.key === "review")?.badge ?? 0;

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    const start = root.current?.querySelector<HTMLElement>("a.active") ?? root.current?.querySelector<HTMLElement>("a");
    start?.focus({ preventScroll: true });
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <nav className="sm" aria-label="Project sections" ref={root}>
      <button
        ref={button}
        type="button"
        className="sm-button"
        aria-expanded={open}
        aria-controls="sm-list"
        onClick={() => setOpen((value) => !value)}
      >
        <span>{active?.label ?? "Sections"}</span>
        {waiting > 0 && current !== "review" ? (
          <span className="badge" aria-label={`${waiting} waiting for review`}>
            {waiting}
          </span>
        ) : null}
        <span className="sm-chevron" aria-hidden="true" />
      </button>
      {open ? (
        <>
          <div className="sm-scrim" onClick={() => setOpen(false)} />
          <ul className="sm-list" id="sm-list">
            {items.map((item) => (
              <li key={item.key}>
                <Link
                  to={item.to}
                  className={item.key === current ? "active" : undefined}
                  aria-current={item.key === current ? "page" : undefined}
                  onClick={() => setOpen(false)}
                >
                  {item.label}
                  {item.badge ? <span className="badge">{item.badge}</span> : null}
                </Link>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </nav>
  );
}
