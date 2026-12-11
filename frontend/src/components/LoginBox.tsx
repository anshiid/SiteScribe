import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, type Role } from "../api";
import { useAuth } from "../auth";
import { PORTALS } from "../portals";
import { RoleGlyph } from "./Glyphs";

export function LoginBox({ role, focused }: { role: Role; focused: boolean }) {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(role, email.trim(), password);
      navigate(`/${role}`, { replace: true });
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Could not reach the server. Is it running?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={`pass${focused ? " is-focus" : ""}`} onSubmit={submit} aria-labelledby={`${role}-title`}>
      <div className="pass-head">
        <RoleGlyph role={role} />
        <div>
          <h2 id={`${role}-title`}>{PORTALS[role].short}</h2>
          <p className="blurb">{PORTALS[role].blurb}</p>
        </div>
      </div>
      <div className="field">
        <label htmlFor={`${role}-email`}>Email</label>
        <input id={`${role}-email`} type="email" name={focused ? "email" : role + "-email"} autoComplete={focused ? "username" : "off"} autoFocus={focused} required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={`${role}-password`}>Password</label>
        <input id={`${role}-password`} type="password" name={focused ? "password" : role + "-secret"} autoComplete={focused ? "current-password" : "new-password"} required value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <button type="submit" className="button" disabled={busy}>
        {busy ? "Signing in" : "Sign in"}
      </button>
    </form>
  );
}

