import { type FormEvent, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { ApiError, type Role } from "../api";
import { useAuth } from "../auth";
import { Brand } from "../components/Brand";
import { PORTALS, ROLES } from "../portals";

export default function Login() {
  const { portal } = useParams();
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!portal || !(ROLES as string[]).includes(portal)) return <Navigate to="/" replace />;
  const role = portal as Role;
  if (user && user.role === role) return <Navigate to={`/${role}`} replace />;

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
    <div className="auth">
      <div className="auth-panel">
        <Brand />
        <h1>{PORTALS[role].short} sign in</h1>
        <p className="lede">{PORTALS[role].blurb}</p>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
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
        <p className="fine">Accounts are created by invitation. Ask your administrator if you need one.</p>
      </div>
    </div>
  );
}
