import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom"; import { api, type Digest, type DigestTask, type Role } from "../api";
import { useAuth } from "../auth";
import { Shell } from "../components/Shell";
import { TowerGauge } from "../components/TowerGauge";
import { NewProject } from "../components/ProjectForm";
import { ArchivedProjects } from "../components/ArchivedProjects";

const STATUS_LABEL: Record<string, string> = {
  green: "On track",
  amber: "At risk",
  red: "Off track",
  no_data: "No data yet",
};

interface Workspace {
  llm_mode: string;
  allow_external_llm: boolean;
  external_llm_configured: boolean;
}

type Located = DigestTask & { project: string };

function greeting(name: string): string {
  const hour = new Date().getHours();
  const part = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  return `${part}, ${name.split(" ")[0]}`;
}

function summary(digest: Digest): string {
  const count = digest.projects.length;
  if (count === 0) return "";
  const late =
    digest.overdue_total === 0
      ? "Nothing is overdue"
      : `${digest.overdue_total} overdue ${digest.overdue_total === 1 ? "task" : "tasks"}`;
  return `${late} across ${count} ${count === 1 ? "project" : "projects"}, as of ${digest.as_of}.`;
}

function AdminBrief({ digest }: { digest: Digest }) {
  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: () => api<Workspace>("/api/v1/admin/workspace"),
  });
  const risks = digest.projects.reduce((total, project) => total + project.high_risks.length, 0);
  const data = workspace.data;
  return (
    <section className="brief" aria-label="Workspace">
      <h2>Your workspace</h2>
      <dl className="brief-stats">
        <div>
          <dt>Projects</dt>
          <dd>{digest.projects.length}</dd>
        </div>
        <div>
          <dt>Overdue tasks</dt>
          <dd>{digest.overdue_total}</dd>
        </div>
        <div>
          <dt>High risks</dt>
          <dd>{risks}</dd>
        </div>
      </dl>
      <p className="brief-note">
        {data
          ? `AI mode: ${data.llm_mode}. External AI is ${data.allow_external_llm ? "on" : "off"}${
              data.external_llm_configured ? "" : " (no key is set on the server)"
            }.`
          : "Checking AI settings"}
      </p>
    </section>
  );
}

function ManagerBrief({ digest }: { digest: Digest }) {
  const late: Located[] = digest.projects
    .flatMap((project) => project.overdue.map((task) => ({ ...task, project: project.name })))
    .sort((a, b) => (b.days_overdue ?? 0) - (a.days_overdue ?? 0))
    .slice(0, 6);
  return (
    <section className="brief" aria-label="Needs attention">
      <h2>Needs attention</h2>
      {late.length === 0 ? (
        <p className="brief-note">Nothing is overdue. A good moment to review what the AI found.</p>
      ) : (
        <ul className="brief-list">
          {late.map((task) => (
            <li key={`${task.project}-${task.id}`}>
              <span>
                {task.title}
                <br />
                <span className="brief-meta">
                  {task.project}, {task.owner ?? "unassigned"}
                </span>
              </span>
              <span className="brief-flag">{task.days_overdue} days late</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function MemberBrief({ digest }: { digest: Digest }) {
  const soon: Located[] = digest.projects
    .flatMap((project) => project.upcoming.map((task) => ({ ...task, project: project.name })))
    .sort((a, b) => (a.due_date ?? "").localeCompare(b.due_date ?? ""))
    .slice(0, 6);
  return (
    <section className="brief" aria-label="Coming up">
      <h2>Coming up</h2>
      {soon.length === 0 ? (
        <p className="brief-note">Nothing is due in the next 7 days.</p>
      ) : (
        <ul className="brief-list">
          {soon.map((task) => (
            <li key={`${task.project}-${task.id}`}>
              <span>
                {task.title}
                <br />
                <span className="brief-meta">
                  {task.project}, {task.owner ?? "unassigned"}
                </span>
              </span>
              <span className="brief-flag">{task.due_date}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Brief({ role, digest }: { role: Role; digest: Digest }) {
  if (role === "admin") return <AdminBrief digest={digest} />;
  if (role === "manager") return <ManagerBrief digest={digest} />;
  return <MemberBrief digest={digest} />;
}

export default function Overview() {
  const { user } = useAuth();
  const query = useQuery({
    queryKey: ["digest", user?.id],
    queryFn: () => api<Digest>("/api/v1/digest"),
  });
  const digest = query.data;

  return (
    <Shell title={greeting(user?.full_name ?? "")} subtitle={digest ? summary(digest) : undefined}>
      {query.isPending ? <p className="empty">Loading your projects</p> : null}
      {query.isError ? (
        <div className="empty">
          <p className="error" role="alert">
            {query.error.message}
          </p>
          <button type="button" className="link-button" onClick={() => query.refetch()}>
            Try again
          </button>
        </div>
      ) : null}
      {user && user.role !== "member" ? <NewProject /> : null}
      {digest && user ? <Brief role={user.role} digest={digest} /> : null}
      {digest && digest.projects.length === 0 ? (
        <p className="empty">No projects yet. A manager can create one and add you as a member.</p>
      ) : null}
      {digest && digest.projects.length > 0 ? (
        <ul className="board">
          {digest.projects.map((project) => (
            <li key={project.id} className="row">
              <TowerGauge score={project.score} status={project.status} />
              <div>
                <h2><Link className="plain" to={`/${user?.role}/projects/${project.id}`}>{project.name}</Link></h2>
                <p className="row-status">
                  {STATUS_LABEL[project.status]}
                  {project.score !== null ? `, score ${project.score} of 100` : ""}
                </p>
                {project.top_signals.length > 0 ? (
                  <ul className="signals">
                    {project.top_signals.slice(0, 2).map((signal) => (
                      <li key={signal}>{signal}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
              <dl className="row-stats">
                <div>
                  <dt>Overdue</dt>
                  <dd className={project.overdue_count > 0 ? "alert" : ""}>{project.overdue_count}</dd>
                </div>
                <div>
                  <dt>Due this week</dt>
                  <dd>{project.upcoming.length}</dd>
                </div>
                <div>
                  <dt>High risks</dt>
                  <dd className={project.high_risks.length > 0 ? "alert" : ""}>{project.high_risks.length}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ul>
      ) : null}
    {user && user.role !== "member" ? <ArchivedProjects /> : null}
    </Shell>
  );
}

