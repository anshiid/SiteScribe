import { Link } from "react-router-dom";
import type { Role } from "../api";
import { useAuth } from "../auth";
import { Brand } from "../components/Brand";
import { LoginBox } from "../components/LoginBox";
import { SiteScene } from "../components/SiteScene";
import { ROLES } from "../portals";

export default function Landing({ focus }: { focus?: Role }) {
  const { user } = useAuth();
  return (
    <div className="landing">
      <header className="topbar">
        <Brand />
        {user ? (
          <Link className="topbar-link" to={`/${user.role}`}>
            Open my dashboard
          </Link>
        ) : null}
      </header>
      <section className="hero">
        <div>
          <h1>Watch every project rise on schedule.</h1>
          <p className="lede">
            SiteScribe reads meeting notes and site documents, finds the tasks, risks and delays hiding in
            them, and shows what needs attention first.
          </p>
        </div>
        <SiteScene variant="hero" className="hero-art" />
      </section>
      <section className="passes" aria-label="Sign in">
        {ROLES.map((role) => (
          <LoginBox key={role} role={role} focused={focus === role} />
        ))}
      </section>
      <p className="landing-note">Accounts are created by invitation. Ask your administrator if you need one.</p>
    </div>
  );
}
