import { useEffect, useRef } from "react";
import type { Role } from "../api";
import { PORTALS, ROLES } from "../portals";
import { LoginBox } from "./LoginBox";

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

/** Slide-in sign-in: first ask who is signing in, then show only that role's login form. */
export function SignInPanel({
  role,
  onRole,
  onClose,
}: {
  role: Role | null;
  onRole: (role: Role | null) => void;
  onClose: () => void;
}) {
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
      previous?.focus({ preventScroll: true });
    };
  }, []);

  useEffect(() => {
    const first = panel.current?.querySelector<HTMLElement>(role ? "input, button" : ".role-option");
    first?.focus({ preventScroll: true });
  }, [role]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
        return;
      }
      if (event.key !== "Tab" || !panel.current) return;
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="signin">
      <div className="signin-scrim" onClick={onClose} />
      <div className="signin-panel" role="dialog" aria-modal="true" aria-labelledby="signin-title" ref={panel}>
        <div className="signin-top">
          {role ? (
            <button type="button" className="link-button" onClick={() => onRole(null)}>
              Change role
            </button>
          ) : (
            <span />
          )}
          <button type="button" className="link-button" onClick={onClose}>
            Close
          </button>
        </div>
        {role ? (
          <LoginBox role={role} focused />
        ) : (
          <>
            <h2 id="signin-title">Who is signing in?</h2>
            <ul className="role-list">
              {ROLES.map((item) => (
                <li key={item}>
                  <button type="button" className="role-option" onClick={() => onRole(item)}>
                    {PORTALS[item].short}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}
