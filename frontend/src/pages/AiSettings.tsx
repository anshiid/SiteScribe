import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Shell } from "../components/Shell";
import "../admin.css";

interface Workspace {
  id: number;
  name: string;
  allow_external_llm: boolean;
  external_llm_configured: boolean;
  llm_mode: string;
}
interface UsageRow {
  provider: string;
  model: string;
  calls: number;
  successes: number;
  avg_latency_ms: number | null;
  prompt_tokens: number;
  completion_tokens: number;
}

export default function AiSettings() {
  const queryClient = useQueryClient();
  const [days, setDays] = useState(7);
  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: () => api<Workspace>("/api/v1/admin/workspace"),
  });
  const usage = useQuery({
    queryKey: ["llm-usage", days],
    queryFn: () => api<UsageRow[]>(`/api/v1/admin/llm-usage?days=${days}`),
  });
  const toggle = useMutation({
    mutationFn: (allow: boolean) =>
      api<Workspace>("/api/v1/admin/workspace", { method: "PATCH", body: JSON.stringify({ allow_external_llm: allow }) }),
    onSuccess: (updated) => queryClient.setQueryData(["workspace"], updated),
  });

  const data = workspace.data;
  return (
    <Shell title="AI settings" subtitle="Local AI is the default. External AI is used only when you turn it on.">
      <section className="form-card" aria-label="AI mode">
        <h2>Provider</h2>
        {workspace.isPending ? <p>Loading</p> : null}
        {workspace.isError ? (
          <p className="error" role="alert">
            {workspace.error.message}
          </p>
        ) : null}
        {data ? (
          <>
            <p>Server mode: {data.llm_mode}</p>
            <p>
              External AI is {data.allow_external_llm ? "on" : "off"}
              {data.external_llm_configured ? "." : ". No API key is set on the server, so it cannot be turned on."}
            </p>
            <div className="form-actions">
              <button
                type="button"
                className="button small"
                disabled={toggle.isPending || (!data.external_llm_configured && !data.allow_external_llm)}
                onClick={() => toggle.mutate(!data.allow_external_llm)}
              >
                {data.allow_external_llm ? "Turn off external AI" : "Turn on external AI"}
              </button>
            </div>
          </>
        ) : null}
        {toggle.isError ? (
          <p className="error" role="alert">
            {toggle.error.message}
          </p>
        ) : null}
      </section>

      <section className="brief" aria-label="AI usage">
        <h2>Usage</h2>
        <div className="usage-range">
          <label>
            Period
            <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          </label>
        </div>
        {usage.isPending ? <p className="brief-note">Loading</p> : null}
        {usage.isError ? (
          <p className="error" role="alert">
            {usage.error.message}
          </p>
        ) : null}
        {usage.data && usage.data.length === 0 ? <p className="brief-note">No AI calls in this period.</p> : null}
        {usage.data && usage.data.length > 0 ? (
          <div className="table-wrap">
            <table className="usage">
              <thead>
                <tr>
                  <th>Provider</th>
                  <th>Model</th>
                  <th>Calls</th>
                  <th>Succeeded</th>
                  <th>Avg latency</th>
                  <th>Prompt tokens</th>
                  <th>Output tokens</th>
                </tr>
              </thead>
              <tbody>
                {usage.data.map((row) => (
                  <tr key={`${row.provider}-${row.model}`}>
                    <td>{row.provider}</td>
                    <td>{row.model}</td>
                    <td>{row.calls}</td>
                    <td>{row.successes}</td>
                    <td>{row.avg_latency_ms === null ? "n/a" : `${(row.avg_latency_ms / 1000).toFixed(1)} s`}</td>
                    <td>{row.prompt_tokens.toLocaleString()}</td>
                    <td>{row.completion_tokens.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
    </Shell>
  );
}
