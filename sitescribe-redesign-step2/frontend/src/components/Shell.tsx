import { useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { PORTALS } from "../portals";
import { Brand } from "./Brand";

export function Shell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  if (!user) return null;

  async function leave() {
    await signOut();
    queryClient.clear();
    navigate("/", { replace: true });
  }

  const close = () => setOpen(false);

  return (
    <div className="shell">
      <aside className={`rail${open ? " is-open" : ""}`}>
        <div className="rail-head">
          <Brand />
          <button
            type="button"
            className="rail-toggle"
            aria-expanded={open}
            aria-controls="rail-panel"
            onClick={() => setOpen((value) => !value)}
          >
            {open ? "Close" : "Menu"}
          </button>
        </div>
        <div className="rail-panel" id="rail-panel">
          <nav aria-label="Main">
            <NavLink to={`/${user.role}`} end onClick={close}>
              Overview
            </NavLink>
            {user.role !== "member" ? (
              <NavLink to={`/${user.role}/invitations`} onClick={close}>
                Invitations
              </NavLink>
            ) : null}
            {user.role === "admin" ? (
              <NavLink to="/admin/people" onClick={close}>
                People
              </NavLink>
            ) : null}
            {user.role === "admin" ? (
              <NavLink to="/admin/ai-settings" onClick={close}>
                AI settings
              </NavLink>
            ) : null}
          </nav>
          <div className="rail-user">
            <p className="rail-name">{user.full_name}</p>
            <p className="rail-role">{PORTALS[user.role].short}</p>
            <button type="button" className="link-button" onClick={leave}>
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <main className="stage">
        <section className="banner">
          <div>
            <h1>{title}</h1>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
        </section>
        <div className="sheet">{children}</div>
      </main>
    </div>
  );
}
