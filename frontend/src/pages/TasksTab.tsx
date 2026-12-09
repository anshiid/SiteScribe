import { type FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { Member, Task, TaskStatus } from "../types";

const LANES: { status: TaskStatus; label: string }[] = [
  { status: "open", label: "To do" },
  { status: "in_progress", label: "In progress" },
  { status: "blocked", label: "Blocked" },
  { status: "done", label: "Done" },
];

function isLate(task: Task): boolean {
  if (!task.due_date || task.status === "done") return false;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return new Date(`${task.due_date}T00:00:00`) < today;
}

export function TasksTab({ projectId, isManager, userId }: { projectId: number; isManager: boolean; userId: number }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/projects/${projectId}`;
  const tasks = useQuery({
    queryKey: ["tasks", projectId],
    queryFn: () => api<Task[]>(`${base}/tasks?review_state=confirmed`),
  });
  const members = useQuery({
    queryKey: ["members", projectId],
    queryFn: () => api<Member[]>(`${base}/members`),
    enabled: isManager,
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
    queryClient.invalidateQueries({ queryKey: ["health", projectId] });
    queryClient.invalidateQueries({ queryKey: ["digest"] });
  };

  const changeStatus = useMutation({
    mutationFn: (change: { id: number; status: TaskStatus }) =>
      api<Task>(`${base}/tasks/${change.id}`, { method: "PATCH", body: JSON.stringify({ status: change.status }) }),
    onSuccess: refresh,
  });

  const [title, setTitle] = useState("");
  const [owner, setOwner] = useState("");
  const [due, setDue] = useState("");
  const [priority, setPriority] = useState("");
  const create = useMutation({
    mutationFn: () =>
      api<Task>(`${base}/tasks`, {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          ...(owner ? { owner_user_id: Number(owner) } : {}),
          ...(due ? { due_date: due } : {}),
          ...(priority ? { priority } : {}),
        }),
      }),
    onSuccess: () => {
      setTitle("");
      setOwner("");
      setDue("");
      setPriority("");
      refresh();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  const list = tasks.data ?? [];
  return (
    <div>
      {isManager ? (
        <form className="formbar" onSubmit={submit}>
          <div className="field">
            <label htmlFor="task-title">New task</label>
            <input id="task-title" required value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="task-owner">Owner</label>
            <select id="task-owner" className="select" value={owner} onChange={(e) => setOwner(e.target.value)}>
              <option value="">Nobody yet</option>
              {(members.data ?? []).map((member) => (
                <option key={member.id} value={member.id}>
                  {member.full_name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="task-due">Due date</label>
            <input id="task-due" type="date" value={due} onChange={(e) => setDue(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="task-priority">Priority</label>
            <select id="task-priority" className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="">Not set</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
          <button type="submit" className="button" disabled={create.isPending}>
            Add task
          </button>
          {create.isError ? (
            <p className="error" role="alert">
              {create.error.message}
            </p>
          ) : null}
        </form>
      ) : null}

      {tasks.isPending ? <p className="empty">Loading tasks</p> : null}
      {tasks.isError ? (
        <p className="error" role="alert">
          {tasks.error.message}
        </p>
      ) : null}
      {changeStatus.isError ? (
        <p className="error" role="alert">
          {changeStatus.error.message}
        </p>
      ) : null}
      {tasks.data && list.length === 0 ? (
        <p className="empty">No confirmed tasks yet. Confirm the AI suggestions in Review, or add one above.</p>
      ) : null}

      {list.length > 0 ? (
        <div className="lanes">
          {LANES.map((lane) => {
            const inLane = list.filter((task) => task.status === lane.status);
            return (
              <section key={lane.status} className="lane" aria-label={lane.label}>
                <h3>
                  {lane.label} <span className="muted">{inLane.length}</span>
                </h3>
                {inLane.map((task) => {
                  const canEdit = isManager || task.owner_user_id === userId;
                  const late = isLate(task);
                  return (
                    <article key={task.id} className={`note${late ? " late" : ""}`}>
                      <h4>{task.title}</h4>
                      <small>{task.owner_name ?? "Unassigned"}</small>
                      {task.due_date ? (
                        <small className={late ? "flag" : ""}>
                          Due {task.due_date}
                          {late ? ", late" : ""}
                        </small>
                      ) : null}
                      {task.priority === "high" ? <small className="flag">High priority</small> : null}
                      {task.citation ? <small>From {task.citation}</small> : null}
                      <select
                        className="select"
                        aria-label={`Status of ${task.title}`}
                        value={task.status}
                        disabled={!canEdit || changeStatus.isPending}
                        onChange={(e) => changeStatus.mutate({ id: task.id, status: e.target.value as TaskStatus })}
                      >
                        {LANES.map((option) => (
                          <option key={option.status} value={option.status}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </article>
                  );
                })}
              </section>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
