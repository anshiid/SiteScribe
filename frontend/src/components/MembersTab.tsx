import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { PORTALS } from "../portals";
import type { Member } from "../types";
import "../admin.css";

type Person = Member & { is_active?: boolean };

export function MembersTab({ projectId, isManager }: { projectId: number; isManager: boolean }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [choice, setChoice] = useState("");

  const members = useQuery({
    queryKey: ["members", projectId],
    queryFn: () => api<Member[]>(`/api/v1/projects/${projectId}/members`),
  });
  const people = useQuery({
    queryKey: ["users"],
    enabled: isManager,
    queryFn: () => api<Person[]>("/api/v1/users"),
  });

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["members", projectId] });
  const add = useMutation({
    mutationFn: (userId: number) =>
      api<Member>(`/api/v1/projects/${projectId}/members`, { method: "POST", body: JSON.stringify({ user_id: userId }) }),
    onSuccess: () => {
      setChoice("");
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (userId: number) => api<void>(`/api/v1/projects/${projectId}/members/${userId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });

  const current = members.data ?? [];
  const taken = new Set(current.map((member) => member.id));
  const candidates = (people.data ?? []).filter((person) => (person.is_active ?? true) && !taken.has(person.id));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (choice) add.mutate(Number(choice));
  }

  function leave(member: Member) {
    if (window.confirm(`Remove ${member.full_name} from this project?`)) remove.mutate(member.id);
  }

  return (
    <section aria-label="Members">
      {isManager ? (
        <form className="member-add" onSubmit={submit} aria-label="Add member">
          <label>
            Add a person
            <select value={choice} onChange={(e) => setChoice(e.target.value)}>
              <option value="">{candidates.length === 0 ? "No one left to add" : "Choose a person"}</option>
              {candidates.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.full_name} ({PORTALS[person.role as keyof typeof PORTALS]?.short ?? person.role})
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="button small" disabled={!choice || add.isPending}>
            {add.isPending ? "Adding" : "Add to project"}
          </button>
        </form>
      ) : null}
      {add.isError || remove.isError || people.isError ? (
        <p className="error" role="alert">
          {(add.error ?? remove.error ?? people.error)?.message}
        </p>
      ) : null}
      {members.isPending ? <p className="empty">Loading members</p> : null}
      {members.isError ? <p className="error" role="alert">{members.error.message}</p> : null}
      {members.data ? (
        <ul className="brief-list">
          {current.map((member) => (
            <li key={member.id}>
              <span>
                {member.full_name}
                <br />
                <span className="brief-meta">
                  {member.email}, {PORTALS[member.role as keyof typeof PORTALS]?.short ?? member.role}
                </span>
              </span>
              {isManager ? (
                <button
                  type="button"
                  className="button small quiet"
                  disabled={remove.isPending || member.id === user?.id}
                  title={member.id === user?.id ? "You cannot remove yourself" : undefined}
                  onClick={() => leave(member)}
                >
                  Remove
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
