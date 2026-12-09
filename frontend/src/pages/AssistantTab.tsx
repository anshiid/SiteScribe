import { type FormEvent, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { cap } from "../labels";
import type { ActionItem, ChatReply } from "../types2";

interface Entry {
  role: "user" | "assistant";
  text: string;
  steps?: string[];
  actions?: ActionItem[];
}

const STARTERS = ["Which tasks are overdue?", "How healthy is this project?", "Search the documents for delays"];

export function AssistantTab({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/projects/${projectId}/agent`;
  const [entries, setEntries] = useState<Entry[]>([]);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const chat = useMutation({
    mutationFn: (message: string) =>
      api<ChatReply>(`${base}/chat`, {
        method: "POST",
        body: JSON.stringify({ message, ...(sessionId ? { session_id: sessionId } : {}) }),
      }),
    onSuccess: (reply) => {
      setSessionId(reply.session_id);
      setEntries((current) => [
        ...current,
        {
          role: "assistant",
          text: reply.answer,
          steps: reply.steps.map((step) => cap(step.tool)),
          actions: reply.pending_actions,
        },
      ]);
    },
    onError: (failure) => setError(failure.message),
  });

  const decide = useMutation({
    mutationFn: (choice: { id: number; verb: "confirm" | "reject" }) =>
      api<ActionItem>(`${base}/actions/${choice.id}/${choice.verb}`, { method: "POST" }),
    onSuccess: (action) => {
      setEntries((current) =>
        current.map((entry) => ({
          ...entry,
          actions: entry.actions?.map((item) => (item.id === action.id ? action : item)),
        })),
      );
      queryClient.invalidateQueries();
    },
    onError: (failure) => setError(failure.message),
  });

  function send(message: string) {
    const clean = message.trim();
    if (!clean || chat.isPending) return;
    setError(null);
    setEntries((current) => [...current, { role: "user", text: clean }]);
    setText("");
    chat.mutate(clean);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(text);
  }

  return (
    <div className="chat">
      <p className="muted">
        Ask about this project's tasks, risks, health or documents. Any change the assistant proposes only happens after
        you confirm it.
      </p>
      <div className="chat-log" aria-live="polite">
        {entries.length === 0 ? (
          <div className="starters">
            {STARTERS.map((starter) => (
              <button key={starter} type="button" className="button-ghost" onClick={() => send(starter)}>
                {starter}
              </button>
            ))}
          </div>
        ) : null}
        {entries.map((entry, index) => (
          <div key={index} className={`bubble bubble-${entry.role}`}>
            {entry.text}
            {entry.steps && entry.steps.length > 0 ? <small>Looked at: {entry.steps.join(", ")}</small> : null}
            {entry.actions?.map((action) => (
              <div key={action.id} className="action-card">
                <p>{action.description}</p>
                {action.status === "pending" ? (
                  <div className="actions">
                    <button type="button" className="button" disabled={decide.isPending} onClick={() => decide.mutate({ id: action.id, verb: "confirm" })}>
                      Confirm
                    </button>
                    <button type="button" className="button-ghost" disabled={decide.isPending} onClick={() => decide.mutate({ id: action.id, verb: "reject" })}>
                      Reject
                    </button>
                  </div>
                ) : (
                  <p className="muted">
                    {action.status === "executed" ? (action.result ?? "Done.") : `${cap(action.status)}${action.result ? `: ${action.result}` : ""}`}
                  </p>
                )}
              </div>
            ))}
          </div>
        ))}
        {chat.isPending ? <p className="muted">Thinking. A local model can take up to a minute.</p> : null}
      </div>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <form className="chat-form" onSubmit={submit}>
        <input aria-label="Message" placeholder="Ask something about this project" value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className="button" disabled={chat.isPending || !text.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
