import "../project.css";
import "../project2.css";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { ProjectSettings } from "../components/ProjectForm";
import { AddMenu } from "../components/AddMenu";
import { SectionMenu, type SectionItem } from "../components/SectionMenu";
import { Shell } from "../components/Shell";
import { TowerGauge } from "../components/TowerGauge";
import { STATUS_LABEL } from "../labels";
import type { Dependency, Health, Project, Risk, Task } from "../types";
import { AssistantTab } from "./AssistantTab";
import { DocumentsTab } from "./DocumentsTab";
import { MembersTab } from "../components/MembersTab";
import { ReviewTab } from "./ReviewTab";
import { RisksTab } from "./RisksTab";
import { TasksTab } from "./TasksTab";
import { TimelineTab } from "./TimelineTab";

const TABS = ["tasks", "risks", "timeline", "documents", "assistant", "members", "review"];

function HealthBlock({ health }: { health: Health }) {
  return (
    <section className="health" aria-label="Project health">
      <TowerGauge score={health.score} status={health.status} />
      <div>
        <p className="health-line">
          {STATUS_LABEL[health.status]}
          {health.score !== null ? `, ${health.score} of 100` : ""}
        </p>
        <p className="muted">{health.completion_pct}% of tasks are done</p>
        {health.deductions.length > 0 ? (
          <details>
            <summary>Why this score</summary>
            <ul className="plain-list">
              {health.deductions.map((item) => (
                <li key={item.reason}>
                  {item.reason}: {item.count}, minus {item.points}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </div>
      {health.signals.length > 0 ? (
        <ul className="signals">
          {health.signals.slice(0, 4).map((signal) => (
            <li key={signal.message}>{signal.message}</li>
          ))}
        </ul>
      ) : (
        <p className="muted">Nothing needs attention right now.</p>
      )}
    </section>
  );
}

export default function ProjectPage() {
  const { user } = useAuth();
  const { projectId, tab } = useParams();
  const id = Number(projectId);
  const valid = Number.isInteger(id) && id > 0;
  const isManager = user?.role === "admin" || user?.role === "manager";

  const project = useQuery({
    queryKey: ["project", id],
    queryFn: () => api<Project>(`/api/v1/projects/${id}`),
    enabled: valid,
  });
  const health = useQuery({
    queryKey: ["health", id],
    queryFn: () => api<Health>(`/api/v1/projects/${id}/health`),
    enabled: valid,
  });
  const waiting = useQuery({
    queryKey: ["review-count", id],
    enabled: valid && isManager,
    queryFn: async () => {
      const base = `/api/v1/projects/${id}`;
      const filter = "?review_state=suggested";
      const [tasks, risks, links] = await Promise.all([
        api<Task[]>(`${base}/tasks${filter}`),
        api<Risk[]>(`${base}/risks${filter}`),
        api<Dependency[]>(`${base}/dependencies${filter}`),
      ]);
      return tasks.length + risks.length + links.length;
    },
  });

  const navigate = useNavigate();
  const [addFor, setAddFor] = useState<string | null>(null);
  const activeTab = tab ?? "tasks";
  useEffect(() => {
    setAddFor((value) => (value && value !== activeTab ? null : value));
  }, [activeTab]);
  useEffect(() => {
    if (addFor !== activeTab) return undefined;
    const timer = window.setTimeout(() => {
      const form = document.querySelector<HTMLElement>(".composer .formbar, .composer .member-add");
      form?.scrollIntoView({ block: "center", behavior: "smooth" });
      form?.querySelector<HTMLElement>("input, select, textarea")?.focus({ preventScroll: true });
    }, 150);
    return () => window.clearTimeout(timer);
  }, [addFor, activeTab]);

  if (!user || !valid) return <Navigate to="/" replace />;
  const base = `/${user.role}/projects/${id}`;
  const current = tab ?? "tasks";
  if (!TABS.includes(current) || (current === "review" && !isManager)) {
    return <Navigate to={`${base}/tasks`} replace />;
  }
  if (project.isError) {
    return (
      <Shell title="Project not found">
        <p className="empty">
          This project does not exist, or you are not a member of it.{" "}
          <Link to={`/${user.role}`}>Back to overview</Link>
        </p>
      </Shell>
    );
  }

  const addOptions = [
    ...(isManager ? [{ key: "tasks", label: "New task" }, { key: "risks", label: "New risk" }] : []),
    { key: "documents", label: "Upload document" },
    ...(isManager ? [{ key: "members", label: "Add member" }] : []),
  ];
  const pick = (key: string) => {
    setAddFor(key);
    if (key !== current) navigate(`${base}/${key}`);
  };

  const sections: SectionItem[] = [
    { key: "tasks", label: "Tasks", to: `${base}/tasks` },
    { key: "risks", label: "Risks", to: `${base}/risks` },
    { key: "timeline", label: "Timeline", to: `${base}/timeline` },
    { key: "documents", label: "Documents", to: `${base}/documents` },
    { key: "assistant", label: "Assistant", to: `${base}/assistant` },
    { key: "members", label: "Members", to: `${base}/members` },
    ...(isManager ? [{ key: "review", label: "Review", to: `${base}/review`, badge: waiting.data || undefined }] : []),
  ];

  return (
    <Shell title={project.data?.name ?? "Project"} subtitle={project.data?.description ?? undefined}>
      <Link className="back plain" to={`/${user.role}`}>
        Back to overview
      </Link>
      {isManager && project.data ? <ProjectSettings project={project.data} /> : null}
      {health.data ? <HealthBlock health={health.data} /> : null}
      {!isManager ? (
        <p className="muted" style={{ marginBottom: "0.75rem" }}>
          You see the tasks assigned to you.
        </p>
      ) : null}
      <div className="project-bar">
        <SectionMenu items={sections} current={current} />
        {addOptions.length > 0 ? (
          <AddMenu items={addOptions} active={addFor === current} onPick={pick} onClose={() => setAddFor(null)} />
        ) : null}
      </div>
      <div className={`composer${addFor === current ? " is-adding" : ""}`}>
      {current === "tasks" ? <TasksTab projectId={id} isManager={isManager} userId={user.id} /> : null}
      {current === "risks" ? <RisksTab projectId={id} isManager={isManager} /> : null}
      {current === "timeline" ? <TimelineTab projectId={id} /> : null}
      {current === "documents" ? <DocumentsTab projectId={id} isManager={isManager} /> : null}
      {current === "assistant" ? <AssistantTab projectId={id} /> : null}
      {current === "members" ? <MembersTab projectId={id} isManager={isManager} /> : null}
      {current === "review" ? <ReviewTab projectId={id} /> : null}
      </div>
    </Shell>
  );
}
