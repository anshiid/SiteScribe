import { useEffect, useRef, useState } from "react";

export interface AddItem {
  key: string;
  label: string;
}

/**
 * "Add new" button for a project. Closed: it opens a list of things to create. While the matching
 * form is showing, the same button becomes "Close" and hides the form again.
 */
export function AddMenu({
  items,
  active,
  onPick,
  onClose,
}: {
  items: AddItem[];
  active: boolean;
  onPick: (key: string) => void;
  onClose: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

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
    root.current?.querySelector<HTMLElement>("button.sm-item")?.focus({ preventScroll: true });
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="sm sm-right" ref={root}>
      <button
        ref={button}
        type="button"
        className="sm-button sm-add"
        aria-expanded={active ? undefined : open}
        aria-controls={active ? undefined : "add-list"}
        onClick={() => {
          if (active) onClose();
          else setOpen((value) => !value);
        }}
      >
        <span className={`sm-plus${active ? " is-x" : ""}`} aria-hidden="true" />
        <span>{active ? "Close" : "Add new"}</span>
      </button>
      {open && !active ? (
        <>
          <div className="sm-scrim" onClick={() => setOpen(false)} />
          <ul className="sm-list" id="add-list">
            {items.map((item) => (
              <li key={item.key}>
                <button
                  type="button"
                  className="sm-item"
                  onClick={() => {
                    setOpen(false);
                    onPick(item.key);
                  }}
                >
                  {item.label}
                </button>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </div>
  );
}
