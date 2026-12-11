import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { Project } from "../types";
import "../admin.css";

const STATUSES: [string, string][] = [
  ["active", "Active"],
  ["on_hold", "On hold"],
  ["completed", "Completed"],
  ["archived", "Archived"],
];

export function NewProject() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const create = useMutation({
    mutationFn: () =>
      api<Project>("/api/v1/projects", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), description: description.trim() || null }),
      }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["digest"] });
      setOpen(false);
      setName("");
      setDescription("");
      navigate(`/${user?.role}/projects/${project.id}`);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) create.mutate();
  }

  if (!open) {
    return (
      <div className="tools">
        <button type="button" className="button small" onClick={() => setOpen(true)}>
          New project
        </button>
      </div>
    );
  }
  return (
    <form className="form-card" onSubmit={submit} aria-label="New project">
      <h2>New project</h2>
      <label>
        Name
        <input value={name} maxLength={160} onChange={(e) => setName(e.target.value)} autoFocus required />
      </label>
      <label>
        Description (optional)
        <textarea value={description} maxLength={5000} onChange={(e) => setDescription(e.target.value)} />
      </label>
      {create.isError ? (
        <p className="error" role="alert">
          {create.error.message}
        </p>
      ) : null}
      <div className="form-actions">
        <button type="submit" className="button small" disabled={create.isPending || !name.trim()}>
          {create.isPending ? "Creating" : "Create project"}
        </button>
        <button type="button" className="button small quiet" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function ProjectSettings({ project }: { project: Project }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description ?? "");
  const [status, setStatus] = useState(project.status);

  const save = useMutation({
    mutationFn: (changes: { name: string; description: string; status: string }) =>
      api<Project>(`/api/v1/projects/${project.id}`, { method: "PATCH", body: JSON.stringify(changes) }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["project", project.id], updated);
      queryClient.invalidateQueries({ queryKey: ["digest"] });
      queryClient.invalidateQueries({ queryKey: ["archived-projects"] });
      setName(updated.name);
      setDescription(updated.description ?? "");
      setStatus(updated.status);
      setOpen(false);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) save.mutate({ name: name.trim(), description: description.trim(), status });
  }

  function toggleArchive() {
    const archiving = project.status !== "archived";
    if (archiving && !window.confirm("Archive this project? You can restore it later.")) return;
    save.mutate({ name: project.name, description: project.description ?? "", status: archiving ? "archived" : "active" });
  }

  return (
    <>
      <div className="tools">
        <button type="button" className="button small quiet" onClick={() => setOpen(!open)}>
          {open ? "Close settings" : "Project settings"}
        </button>
      </div>
      {open ? (
        <form className="form-card" onSubmit={submit} aria-label="Project settings">
          <h2>Project settings</h2>
          <label>
            Name
            <input value={name} maxLength={160} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label>
            Description
            <textarea value={description} maxLength={5000} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <label>
            Status
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              {STATUSES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {save.isError ? (
            <p className="error" role="alert">
              {save.error.message}
            </p>
          ) : null}
          <div className="form-actions">
            <button type="submit" className="button small" disabled={save.isPending || !name.trim()}>
              {save.isPending ? "Saving" : "Save changes"}
            </button>
            <button type="button" className="button small quiet" disabled={save.isPending} onClick={toggleArchive}>
              {project.status === "archived" ? "Restore project" : "Archive project"}
            </button>
          </div>
        </form>
      ) : null}
    </>
  );
}
