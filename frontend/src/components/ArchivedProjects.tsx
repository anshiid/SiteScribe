import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { Project } from "../types";
import "../admin.css";

export function ArchivedProjects() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const archived = useQuery({
    queryKey: ["archived-projects"],
    queryFn: async () => {
      const all = await api<Project[]>("/api/v1/projects?include_archived=true");
      return all.filter((project) => project.status === "archived");
    },
  });
  const restore = useMutation({
    mutationFn: (id: number) =>
      api<Project>(`/api/v1/projects/${id}`, { method: "PATCH", body: JSON.stringify({ status: "active" }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["archived-projects"] });
      queryClient.invalidateQueries({ queryKey: ["digest"] });
    },
  });

  if (!archived.data || archived.data.length === 0) return null;
  return (
    <section className="brief" aria-label="Archived projects">
      <h2>Archived projects</h2>
      <ul className="brief-list">
        {archived.data.map((project) => (
          <li key={project.id}>
            <span>
              <Link className="plain" to={`/${user?.role}/projects/${project.id}`}>
                {project.name}
              </Link>
            </span>
            <button
              type="button"
              className="button small quiet"
              disabled={restore.isPending}
              onClick={() => restore.mutate(project.id)}
            >
              Restore
            </button>
          </li>
        ))}
      </ul>
      {restore.isError ? (
        <p className="error" role="alert">
          {restore.error.message}
        </p>
      ) : null}
    </section>
  );
}
