import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { Shell } from "../components/Shell";
import { PORTALS } from "../portals";
import type { Project } from "../types";
import "../admin.css";

interface Invitation {
  id: number;
  email: string;
  role: string;
  project_id: number | null;
  expires_at: string;
  accepted_at: string | null;
}
interface Created extends Invitation {
  invite_link: string;
}

// The API may send datetimes without a timezone; treat those as UTC.
function when(value: string): Date {
  return new Date(/(Z|[+-]\d\d:?\d\d)$/.test(value) ? value : value + "Z");
}

function roleLabel(role: string): string {
  return PORTALS[role as keyof typeof PORTALS]?.short ?? role;
}

export default function Invitations() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roles = user?.role === "admin" ? ["member", "manager", "admin"] : ["member"];
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("member");
  const [projectId, setProjectId] = useState("");
  const [created, setCreated] = useState<Created | null>(null);
  const [copied, setCopied] = useState(false);

  const projects = useQuery({
    queryKey: ["projects-list"],
    queryFn: () => api<Project[]>("/api/v1/projects"),
  });
  const pending = useQuery({
    queryKey: ["invitations"],
    queryFn: () => api<Invitation[]>("/api/v1/invitations"),
  });

  const invite = useMutation({
    mutationFn: () =>
      api<Created>("/api/v1/invitations", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), role, project_id: projectId ? Number(projectId) : null }),
      }),
    onSuccess: (result) => {
      setCreated(result);
      setCopied(false);
      setEmail("");
      queryClient.invalidateQueries({ queryKey: ["invitations"] });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: number) => api<void>(`/api/v1/invitations/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["invitations"] }),
  });

  const names = new Map((projects.data ?? []).map((project) => [project.id, project.name] as const));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (email.trim()) invite.mutate();
  }

  async function copy() {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.invite_link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  function cancel(item: Invitation) {
    if (window.confirm(`Revoke the invitation for ${item.email}?`)) revoke.mutate(item.id);
  }

  return (
    <Shell title="Invitations" subtitle="Invite people by email. Each link works once and expires.">
      <form className="form-card" onSubmit={submit} aria-label="Invite someone">
        <h2>Invite someone</h2>
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" required />
        </label>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value)} disabled={roles.length === 1}>
            {roles.map((value) => (
              <option key={value} value={value}>
                {roleLabel(value)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Add to a project (optional)
          <select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
            <option value="">No project yet</option>
            {(projects.data ?? []).map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </label>
        {invite.isError ? (
          <p className="error" role="alert">
            {invite.error.message}
          </p>
        ) : null}
        <div className="form-actions">
          <button type="submit" className="button small" disabled={invite.isPending || !email.trim()}>
            {invite.isPending ? "Creating" : "Create invitation"}
          </button>
        </div>
      </form>

      {created ? (
        <section className="form-card invite-link" aria-label="Invitation link">
          <h2>Link for {created.email}</h2>
          <p>Copy it now and send it yourself. It will not be shown again.</p>
          <input readOnly value={created.invite_link} onFocus={(e) => e.currentTarget.select()} aria-label="Invitation link" />
          <div className="form-actions">
            <button type="button" className="button small" onClick={copy}>
              {copied ? "Copied" : "Copy link"}
            </button>
            <button type="button" className="button small quiet" onClick={() => setCreated(null)}>
              Done
            </button>
          </div>
        </section>
      ) : null}

      <section className="brief" aria-label="Pending invitations">
        <h2>Pending invitations</h2>
        {pending.isPending ? <p className="brief-note">Loading</p> : null}
        {pending.isError ? (
          <p className="error" role="alert">
            {pending.error.message}
          </p>
        ) : null}
        {pending.data && pending.data.length === 0 ? <p className="brief-note">No pending invitations.</p> : null}
        {pending.data && pending.data.length > 0 ? (
          <ul className="brief-list">
            {pending.data.map((item) => {
              const expired = when(item.expires_at).getTime() <= Date.now();
              return (
                <li key={item.id}>
                  <span>
                    {item.email}
                    <br />
                    <span className="brief-meta">
                      {roleLabel(item.role)}
                      {item.project_id !== null ? `, ${names.get(item.project_id) ?? `project ${item.project_id}`}` : ""}
                      {expired ? ", expired" : `, expires ${when(item.expires_at).toLocaleString()}`}
                    </span>
                  </span>
                  <button type="button" className="button small quiet" disabled={revoke.isPending} onClick={() => cancel(item)}>
                    Revoke
                  </button>
                </li>
              );
            })}
          </ul>
        ) : null}
        {revoke.isError ? (
          <p className="error" role="alert">
            {revoke.error.message}
          </p>
        ) : null}
      </section>
    </Shell>
  );
}
