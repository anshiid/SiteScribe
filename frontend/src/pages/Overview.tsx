import { useQuery } from "@tanstack/react-query";
import { api, type Digest } from "../api";
import { useAuth } from "../auth";
import { Shell } from "../components/Shell";
import { SpiritLevel } from "../components/SpiritLevel";

const STATUS_LABEL: Record<string, string> = {
  green: "On track",
  amber: "At risk",
  red: "Off track",
  no_data: "No data yet",
};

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
      {digest && digest.projects.length === 0 ? (
        <p className="empty">No projects yet. A manager can create one and add you as a member.</p>
      ) : null}
      {digest && digest.projects.length > 0 ? (
        <ul className="board">
          {digest.projects.map((project) => (
            <li key={project.id} className="row">
              <SpiritLevel score={project.score} status={project.status} />
              <div>
                <h2>{project.name}</h2>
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
    </Shell>
  );
}
