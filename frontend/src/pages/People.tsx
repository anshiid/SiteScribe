import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { Shell } from "../components/Shell";
import { PORTALS } from "../portals";
import "../admin.css";

interface Person {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

export default function People() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const people = useQuery({
    queryKey: ["users"],
    queryFn: () => api<Person[]>("/api/v1/users"),
  });
  const setActive = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) =>
      api<Person>(`/api/v1/users/${id}`, { method: "PATCH", body: JSON.stringify({ is_active: active }) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["users"] }),
  });

  function toggle(person: Person) {
    if (person.is_active && !window.confirm(`Deactivate ${person.full_name}? They will be signed out and cannot log in.`)) return;
    setActive.mutate({ id: person.id, active: !person.is_active });
  }

  return (
    <Shell title="People" subtitle="Everyone in your workspace. Deactivating someone signs them out.">
      <section className="brief" aria-label="People">
        {people.isPending ? <p className="brief-note">Loading</p> : null}
        {people.isError ? (
          <p className="error" role="alert">
            {people.error.message}
          </p>
        ) : null}
        {setActive.isError ? (
          <p className="error" role="alert">
            {setActive.error.message}
          </p>
        ) : null}
        {people.data ? (
          <ul className="brief-list">
            {people.data.map((person) => (
              <li key={person.id}>
                <span>
                  {person.full_name}
                  <br />
                  <span className="brief-meta">
                    {person.email}, {PORTALS[person.role as keyof typeof PORTALS]?.short ?? person.role}
                    {person.is_active ? "" : ", deactivated"}
                  </span>
                </span>
                <button
                  type="button"
                  className="button small quiet"
                  disabled={setActive.isPending || person.id === user?.id}
                  title={person.id === user?.id ? "You cannot change your own status" : undefined}
                  onClick={() => toggle(person)}
                >
                  {person.is_active ? "Deactivate" : "Reactivate"}
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </Shell>
  );
}
