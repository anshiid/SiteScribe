import { type FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { cap } from "../labels";
import type { Risk } from "../types";

const STATUSES = ["open", "mitigating", "resolved", "accepted"];
const CATEGORIES = ["schedule", "cost", "safety", "quality", "resource", "other"];

export function RisksTab({ projectId, isManager }: { projectId: number; isManager: boolean }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/projects/${projectId}`;
  const risks = useQuery({
    queryKey: ["risks", projectId],
    queryFn: () => api<Risk[]>(`${base}/risks?review_state=confirmed`),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["risks", projectId] });
    queryClient.invalidateQueries({ queryKey: ["health", projectId] });
    queryClient.invalidateQueries({ queryKey: ["digest"] });
  };

  const changeStatus = useMutation({
    mutationFn: (change: { id: number; status: string }) =>
      api<Risk>(`${base}/risks/${change.id}`, { method: "PATCH", body: JSON.stringify({ status: change.status }) }),
    onSuccess: refresh,
  });

  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState("medium");
  const [category, setCategory] = useState("other");
  const create = useMutation({
    mutationFn: () =>
      api<Risk>(`${base}/risks`, { method: "POST", body: JSON.stringify({ title: title.trim(), severity, category }) }),
    onSuccess: () => {
      setTitle("");
      setSeverity("medium");
      setCategory("other");
      refresh();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  const list = risks.data ?? [];
  return (
    <div>
      {isManager ? (
        <form className="formbar" onSubmit={submit}>
          <div className="field">
            <label htmlFor="risk-title">New risk</label>
            <input id="risk-title" required value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="risk-severity">Severity</label>
            <select id="risk-severity" className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="risk-category">Category</label>
            <select id="risk-category" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATEGORIES.map((item) => (
                <option key={item} value={item}>
                  {cap(item)}
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="button" disabled={create.isPending}>
            Add risk
          </button>
          {create.isError ? (
            <p className="error" role="alert">
              {create.error.message}
            </p>
          ) : null}
        </form>
      ) : null}

      {risks.isPending ? <p className="empty">Loading risks</p> : null}
      {risks.isError ? (
        <p className="error" role="alert">
          {risks.error.message}
        </p>
      ) : null}
      {changeStatus.isError ? (
        <p className="error" role="alert">
          {changeStatus.error.message}
        </p>
      ) : null}
      {risks.data && list.length === 0 ? <p className="empty">No confirmed risks yet.</p> : null}

      {list.length > 0 ? (
        <ul className="rows">
          {list.map((risk) => (
            <li key={risk.id}>
              <span className={`chip chip-${risk.severity}`}>{cap(risk.severity)}</span>
              <div>
                <h3>{risk.title}</h3>
                <p className="muted">
                  {cap(risk.category)}
                  {risk.owner_name ? `, owner ${risk.owner_name}` : ""}
                  {risk.citation ? `, from ${risk.citation}` : ""}
                </p>
                {risk.description ? <p>{risk.description}</p> : null}
              </div>
              {isManager ? (
                <select
                  className="select"
                  aria-label={`Status of ${risk.title}`}
                  value={risk.status}
                  disabled={changeStatus.isPending}
                  onChange={(e) => changeStatus.mutate({ id: risk.id, status: e.target.value })}
                >
                  {STATUSES.map((item) => (
                    <option key={item} value={item}>
                      {cap(item)}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="muted">{cap(risk.status)}</span>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
