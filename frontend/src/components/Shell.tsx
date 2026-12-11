import type { ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { PORTALS } from "../portals";
import { Brand } from "./Brand";
import { SiteScene } from "./SiteScene";

export function Shell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  if (!user) return null;

  async function leave() {
    await signOut();
    queryClient.clear();
    navigate("/", { replace: true });
  }

  return (
    <div className="shell">
      <aside className="rail">
        <Brand />
        <nav aria-label="Main">
          <NavLink to={`/${user.role}`} end>
            Overview
          </NavLink>
        {user.role !== "member" ? <NavLink to={`/${user.role}/invitations`}>Invitations</NavLink> : null}
        {user.role === "admin" ? <NavLink to="/admin/people">People</NavLink> : null}
        {user.role === "admin" ? <NavLink to="/admin/ai-settings">AI settings</NavLink> : null}
        </nav>
        <div className="rail-user">
          <p className="rail-name">{user.full_name}</p>
          <p className="rail-role">{PORTALS[user.role].short}</p>
          <button type="button" className="link-button" onClick={leave}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="stage">
        <section className="banner">
          <div>
            <h1>{title}</h1>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          <SiteScene variant={user.role} className="banner-art" />
        </section>
        <div className="sheet">{children}</div>
      </main>
    </div>
  );
}
