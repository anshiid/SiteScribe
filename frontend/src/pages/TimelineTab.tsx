import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { Task } from "../types";
import type { TimelineData } from "../types2";

const NAVY = "#14213D";
const CORAL = "#FF6B5B";
const DAY = 86_400_000;
const LABEL = 240;
const CHART = 680;
const ROW = 34;
const TOP = 46;

function dayNumber(value: string): number {
  return Math.round(new Date(`${value}T00:00:00Z`).getTime() / DAY);
}

function dayLabel(day: number): string {
  return new Date(day * DAY).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

function short(text: string, limit: number): string {
  return text.length <= limit ? text : `${text.slice(0, limit - 1)}...`;
}

export function TimelineTab({ projectId }: { projectId: number }) {
  const timeline = useQuery({
    queryKey: ["timeline", projectId],
    queryFn: () => api<TimelineData>(`/api/v1/projects/${projectId}/timeline`),
  });
  const tasks = useQuery({
    queryKey: ["tasks", projectId],
    queryFn: () => api<Task[]>(`/api/v1/projects/${projectId}/tasks?review_state=confirmed`),
  });

  if (timeline.isPending) return <p className="empty">Loading timeline</p>;
  if (timeline.isError) {
    return (
      <p className="error" role="alert">
        {timeline.error.message}
      </p>
    );
  }
  const data = timeline.data;
  const rows = data.items;
  if (rows.length === 0) {
    return <p className="empty">No tasks with due dates yet. Give tasks due dates and they will appear here.</p>;
  }

  const days = rows.map((item) => dayNumber(item.due_date as string));
  const today = dayNumber(data.as_of);
  const min = Math.min(...days, today) - 4;
  const span = Math.max(Math.max(...days, today) + 4 - min, 14);
  const x = (day: number) => LABEL + ((day - min) / span) * CHART;
  const y = (index: number) => TOP + index * ROW + ROW / 2;
  const width = LABEL + CHART + 24;
  const height = TOP + rows.length * ROW + 24;
  const ticks = Array.from({ length: 7 }, (_, i) => Math.round(min + (span * i) / 6));
  const position = new Map(
    rows.map((item, index): [number, { x: number; y: number }] => [item.id, { x: x(days[index]), y: y(index) }]),
  );
  const titles = new Map((tasks.data ?? []).map((task): [number, string] => [task.id, task.title]));

  return (
    <div>
      <p className="legend">
        <span>
          <span className="key" />
          On schedule
        </span>
        <span>
          <span className="key key-late" />
          Overdue
        </span>
        <span>
          <span className="key key-risk" />
          At risk because of a task it depends on
        </span>
        <span>Lines join a task to the one it waits for. A dashed coral line means it is scheduled too early.</span>
      </p>
      <div className="timeline-scroll">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Timeline of tasks by due date">
          {rows.map((item, index) => (
            <rect key={`stripe-${item.id}`} x={0} y={TOP + index * ROW} width={width} height={ROW} fill={index % 2 ? "none" : "rgba(20,33,61,0.05)"} />
          ))}
          {ticks.map((tick) => (
            <g key={tick}>
              <line x1={x(tick)} y1={TOP - 8} x2={x(tick)} y2={height - 16} stroke={NAVY} strokeOpacity="0.15" />
              <text x={x(tick)} y={22} fontSize="12" textAnchor="middle" fill={NAVY}>
                {dayLabel(tick)}
              </text>
            </g>
          ))}
          <line x1={x(today)} y1={TOP - 8} x2={x(today)} y2={height - 16} stroke={CORAL} strokeWidth="2" strokeDasharray="5 4" />
          <text x={x(today)} y={38} fontSize="12" fontWeight="700" textAnchor="middle" fill="#B8321F">
            Today
          </text>
          {data.edges.map((edge) => {
            const from = position.get(edge.depends_on_task_id);
            const to = position.get(edge.task_id);
            if (!from || !to) return null;
            const early = to.x < from.x;
            return (
              <path
                key={edge.id}
                d={`M${from.x} ${from.y} V${to.y} H${to.x}`}
                fill="none"
                stroke={early ? CORAL : NAVY}
                strokeWidth="1.6"
                strokeDasharray={early ? "5 3" : undefined}
              />
            );
          })}
          {rows.map((item, index) => {
            const spot = position.get(item.id);
            if (!spot) return null;
            return (
              <g key={item.id}>
                <title>{`${item.title}, due ${item.due_date}${item.owner_name ? `, ${item.owner_name}` : ""}`}</title>
                <text x={10} y={spot.y + 4} fontSize="13" fill={NAVY}>
                  {short(item.title, 32)}
                </text>
                <rect
                  x={spot.x - 7}
                  y={spot.y - 7}
                  width={14}
                  height={14}
                  fill={item.overdue ? CORAL : NAVY}
                  stroke={item.at_risk ? CORAL : NAVY}
                  strokeWidth={item.at_risk ? 3.5 : 1.5}
                />
              </g>
            );
          })}
        </svg>
      </div>
      <details>
        <summary>View as a list</summary>
        <ul className="plain-list">
          {rows.map((item) => (
            <li key={item.id}>
              {item.title}, due {item.due_date}
              {item.overdue ? ", overdue" : ""}
              {item.at_risk ? ", at risk" : ""}
            </li>
          ))}
        </ul>
      </details>
      {data.undated_task_ids.length > 0 ? (
        <p className="muted" style={{ marginTop: "1rem" }}>
          Not on the timeline because they have no due date:{" "}
          {data.undated_task_ids.map((id) => titles.get(id) ?? `Task ${id}`).join(", ")}.
        </p>
      ) : null}
    </div>
  );
}
