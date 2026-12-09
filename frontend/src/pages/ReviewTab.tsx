import { type ReactNode, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { cap } from "../labels";
import type { Dependency, Risk, Task } from "../types";

function Section<T extends { id: number }>({
  title,
  items,
  endpoint,
  projectId,
  render,
}: {
  title: string;
  items: T[];
  endpoint: string;
  projectId: number;
  render: (item: T) => ReactNode;
}) {
  const queryClient = useQueryClient();
  const [picked, setPicked] = useState<number[]>([]);
  const decide = useMutation({
    mutationFn: (state: "confirmed" | "rejected") =>
      api<{ updated: number }>(`/api/v1/projects/${projectId}/${endpoint}/review`, {
        method: "POST",
        body: JSON.stringify({ ids: picked, review_state: state }),
      }),
    onSuccess: () => {
      setPicked([]);
      queryClient.invalidateQueries();
    },
  });
  if (items.length === 0) return null;
  const all = picked.length === items.length;
  const none = picked.length === 0 || decide.isPending;
  return (
    <section className="review-section">
      <h2>
        {title} <span className="muted">({items.length})</span>
      </h2>
      <div className="actions">
        <button type="button" className="button-ghost" onClick={() => setPicked(all ? [] : items.map((item) => item.id))}>
          {all ? "Clear selection" : "Select all"}
        </button>
        <button type="button" className="button" disabled={none} onClick={() => decide.mutate("confirmed")}>
          Confirm selected
        </button>
        <button type="button" className="button-ghost" disabled={none} onClick={() => decide.mutate("rejected")}>
          Reject selected
        </button>
      </div>
      {decide.isError ? (
        <p className="error" role="alert">
          {decide.error.message}
        </p>
      ) : null}
      <ul className="rows review">
        {items.map((item) => (
          <li key={item.id}>
            <input
              type="checkbox"
              aria-label="Select this suggestion"
              checked={picked.includes(item.id)}
              onChange={() =>
                setPicked(picked.includes(item.id) ? picked.filter((id) => id !== item.id) : [...picked, item.id])
              }
            />
            <div>{render(item)}</div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Evidence({ quote, citation }: { quote: string | null; citation: string | null }) {
  return (
    <>
      {quote ? <p className="quote">{quote}</p> : null}
      {citation ? <p className="muted">From {citation}</p> : null}
    </>
  );
}

export function ReviewTab({ projectId }: { projectId: number }) {
  const base = `/api/v1/projects/${projectId}`;
  const tasks = useQuery({ queryKey: ["review-tasks", projectId], queryFn: () => api<Task[]>(`${base}/tasks?review_state=suggested`) });
  const risks = useQuery({ queryKey: ["review-risks", projectId], queryFn: () => api<Risk[]>(`${base}/risks?review_state=suggested`) });
  const links = useQuery({ queryKey: ["review-links", projectId], queryFn: () => api<Dependency[]>(`${base}/dependencies?review_state=suggested`) });
  const loaded = tasks.data && risks.data && links.data;
  const empty = loaded && tasks.data.length + risks.data.length + links.data.length === 0;

  return (
    <div>
      <p className="muted">
        The AI found these in your documents. Nothing here counts toward health scores or reaches your team until you
        confirm it.
      </p>
      {!loaded ? <p className="empty">Loading suggestions</p> : null}
      {empty ? <p className="empty">Nothing is waiting for review.</p> : null}
      <Section
        title="Suggested tasks"
        items={tasks.data ?? []}
        endpoint="tasks"
        projectId={projectId}
        render={(task) => (
          <>
            <h3>{task.title}</h3>
            <p className="muted">
              {task.owner_name ?? "No owner named"}
              {task.due_date ? `, due ${task.due_date}` : ""}
              {task.priority ? `, ${cap(task.priority)} priority` : ""}
            </p>
            <Evidence quote={task.source_quote} citation={task.citation} />
          </>
        )}
      />
      <Section
        title="Suggested risks"
        items={risks.data ?? []}
        endpoint="risks"
        projectId={projectId}
        render={(risk) => (
          <>
            <h3>
              <span className={`chip chip-${risk.severity}`}>{cap(risk.severity)}</span> {risk.title}
            </h3>
            <p className="muted">{cap(risk.category)}</p>
            <Evidence quote={risk.source_quote} citation={risk.citation} />
          </>
        )}
      />
      <Section
        title="Suggested dependencies"
        items={links.data ?? []}
        endpoint="dependencies"
        projectId={projectId}
        render={(link) => (
          <>
            <h3>
              {link.task_title} waits for {link.depends_on_title}
            </h3>
            <Evidence quote={link.source_quote} citation={link.citation} />
          </>
        )}
      />
    </div>
  );
}
