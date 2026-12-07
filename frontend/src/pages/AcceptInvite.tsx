import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, type User } from "../api";
import { Brand } from "../components/Brand";
import { PORTALS } from "../portals";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<User | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await api<User>("/api/v1/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token, full_name: fullName.trim(), password }),
      });
      setCreated(user);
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
        {created ? (
          <>
            <h1>Your account is ready</h1>
            <p className="lede">
              Sign in to the {PORTALS[created.role].short.toLowerCase()} portal with {created.email}.
            </p>
            <Link className="button" to={`/${created.role}/login`}>
              Go to sign in
            </Link>
          </>
        ) : !token ? (
          <>
            <h1>Invitation link incomplete</h1>
            <p className="lede">Open the full link you were sent. If it keeps failing, ask for a new invitation.</p>
          </>
        ) : (
          <>
            <h1>Join your team</h1>
            <p className="lede">Choose how your name appears and set a password.</p>
            <form onSubmit={submit}>
              <div className="field">
                <label htmlFor="name">Full name</label>
                <input id="name" autoComplete="name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="password">Password</label>
                <input id="password" type="password" autoComplete="new-password" minLength={12} required value={password} onChange={(e) => setPassword(e.target.value)} />
                <small>At least 12 characters. A short phrase of several words works well.</small>
              </div>
              {error ? (
                <p className="error" role="alert">
                  {error}
                </p>
              ) : null}
              <button type="submit" className="button" disabled={busy}>
                {busy ? "Creating account" : "Create account"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
