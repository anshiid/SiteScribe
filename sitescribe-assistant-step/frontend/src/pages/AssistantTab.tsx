import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { cap } from "../labels";
import type { ActionItem, ChatReply } from "../types2";

interface Entry {
  role: "user" | "assistant";
  text: string;
  steps?: string[];
  actions?: ActionItem[];
}

interface SessionItem {
  id: number;
  title: string;
  created_at: string;
}

interface StoredMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
}

const STARTERS = ["Which tasks are overdue?", "How healthy is this project?", "Search the documents for delays"];

/** Answers are drawn as paragraphs and numbered lists. Internal ids such as "#4" are never shown. */
function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let items: string[] = [];
  const flush = (key: number) => {
    if (items.length > 0) {
      blocks.push(
        <ol key={`list-${key}`}>
          {items.map((item, position) => (
            <li key={position}>{item}</li>
          ))}
        </ol>,
      );
      items = [];
    }
  };
  text.split("\n").forEach((raw, index) => {
    const line = raw.replace(/\s*#\d+\b/g, "").trim();
    const bullet = line.match(/^(?:\d+[.)]|[-*\u2022])\s+(.*)$/);
    if (bullet) {
      items.push(bullet[1] ?? "");
      return;
    }
    flush(index);
    if (line) blocks.push(<p key={`p-${index}`}>{line}</p>);
  });
  flush(text.length);
  return <>{blocks}</>;
}

export function AssistantTab({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/projects/${projectId}/agent`;
  const storageKey = `sitescribe-assistant-${projectId}`;
  const [entries, setEntries] = useState<Entry[]>([]);
  const [sessionId, setSessionId] = useState<number | null>(() => {
    try {
      const saved = window.sessionStorage.getItem(storageKey);
      return saved ? Number(saved) : null;
    } catch {
      return null;
    }
  });
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  // The session whose messages are already on screen (chatted in this visit), so they are not reloaded over.
  const onScreen = useRef<number | null>(null);

  const sessions = useQuery({
    queryKey: ["agent-sessions", projectId],
    queryFn: () => api<SessionItem[]>(`${base}/sessions`),
  });
  const messages = useQuery({
    queryKey: ["agent-messages", projectId, sessionId],
    enabled: sessionId !== null,
    queryFn: () => api<StoredMessage[]>(`${base}/sessions/${sessionId}/messages`),
  });
  const pending = useQuery({
    queryKey: ["agent-actions", projectId],
    queryFn: () => api<ActionItem[]>(`${base}/actions`),
  });

  function remember(id: number | null) {
    try {
      if (id === null) window.sessionStorage.removeItem(storageKey);
      else window.sessionStorage.setItem(storageKey, String(id));
    } catch {
      /* storage can be blocked; the history list still works */
    }
  }

  // A saved chat that no longer exists (cleared elsewhere) is forgotten.
  useEffect(() => {
    if (sessionId !== null && messages.isError) {
      remember(null);
      setSessionId(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.isError]);

  useEffect(() => {
    if (!messages.data || sessionId === null || onScreen.current === sessionId) return;
    onScreen.current = sessionId;
    setEntries(messages.data.map((item) => ({ role: item.role, text: item.content })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.data, sessionId]);

  const chat = useMutation({
    mutationFn: (message: string) =>
      api<ChatReply>(`${base}/chat`, {
        method: "POST",
        body: JSON.stringify({ message, ...(sessionId ? { session_id: sessionId } : {}) }),
      }),
    onSuccess: (reply) => {
      onScreen.current = reply.session_id;
      remember(reply.session_id);
      setSessionId(reply.session_id);
      setEntries((current) => [
        ...current,
        {
          role: "assistant",
          text: reply.answer,
          steps: [...new Set(reply.steps.map((step) => cap(step.tool)))],
          actions: reply.pending_actions,
        },
      ]);
      queryClient.invalidateQueries({ queryKey: ["agent-sessions", projectId] });
      queryClient.invalidateQueries({ queryKey: ["agent-actions", projectId] });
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

  const clear = useMutation({
    mutationFn: (body: { ids: number[] } | { clear_all: true }) =>
      api<{ deleted: number }>(`${base}/sessions/clear`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (_result, body) => {
      const gone = "clear_all" in body ? null : body.ids;
      if (sessionId !== null && (gone === null || gone.includes(sessionId))) startNew();
      setSelected([]);
      queryClient.invalidateQueries({ queryKey: ["agent-sessions", projectId] });
      queryClient.invalidateQueries({ queryKey: ["agent-actions", projectId] });
    },
    onError: (failure) => setError(failure.message),
  });

  function startNew() {
    onScreen.current = null;
    remember(null);
    setSessionId(null);
    setEntries([]);
    setError(null);
  }

  function open(id: number) {
    if (id === sessionId) {
      setShowHistory(false);
      return;
    }
    onScreen.current = null;
    remember(id);
    setEntries([]);
    setError(null);
    setSessionId(id);
    setShowHistory(false);
  }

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

  const history = sessions.data ?? [];
  const allSelected = history.length > 0 && selected.length === history.length;
  const shownActionIds = new Set(entries.flatMap((entry) => entry.actions?.map((item) => item.id) ?? []));
  const waiting = (pending.data ?? []).filter((item) => !shownActionIds.has(item.id));

  function toggle(id: number) {
    setSelected((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  }

  function clearSelected() {
    if (selected.length === 0) return;
    if (window.confirm(`Clear ${selected.length} selected ${selected.length === 1 ? "chat" : "chats"}? This cannot be undone.`)) {
      clear.mutate({ ids: selected });
    }
  }

  function clearAll() {
    if (window.confirm("Clear all your chats in this project? This cannot be undone.")) clear.mutate({ clear_all: true });
  }

  const actionCard = (action: ActionItem) => (
    <div key={action.id} className="action-card">
      <p>{action.description}</p>
      {action.status === "pending" ? (
        <div className="actions">
          <button type="button" className="button small" disabled={decide.isPending} onClick={() => decide.mutate({ id: action.id, verb: "confirm" })}>
            Confirm
          </button>
          <button type="button" className="button small quiet" disabled={decide.isPending} onClick={() => decide.mutate({ id: action.id, verb: "reject" })}>
            Reject
          </button>
        </div>
      ) : (
        <p className="muted">
          {action.status === "executed" ? (action.result ?? "Done.") : `${cap(action.status)}${action.result ? `: ${action.result}` : ""}`}
        </p>
      )}
    </div>
  );

  return (
    <div className="assistant">
      <aside className={`history${showHistory ? " is-open" : ""}`} aria-label="Chat history">
        <div className="history-head">
          <h3>History</h3>
          <button type="button" className="button small quiet" onClick={startNew}>
            New chat
          </button>
        </div>
        {history.length === 0 ? (
          <p className="muted">{sessions.isPending ? "Loading chats" : "No earlier chats yet."}</p>
        ) : (
          <>
            <label className="history-all">
              <input type="checkbox" checked={allSelected} onChange={() => setSelected(allSelected ? [] : history.map((item) => item.id))} />
              Select all
            </label>
            <ul className="history-list">
              {history.map((item) => (
                <li key={item.id} className={item.id === sessionId ? "is-active" : undefined}>
                  <input type="checkbox" aria-label={`Select chat: ${item.title}`} checked={selected.includes(item.id)} onChange={() => toggle(item.id)} />
                  <button type="button" className="history-item" onClick={() => open(item.id)}>
                    <span>{item.title}</span>
                    <small>{new Date(item.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</small>
                  </button>
                </li>
              ))}
            </ul>
            <div className="history-actions">
              <button type="button" className="button small quiet" disabled={selected.length === 0 || clear.isPending} onClick={clearSelected}>
                Clear selected{selected.length > 0 ? ` (${selected.length})` : ""}
              </button>
              <button type="button" className="button small quiet" disabled={clear.isPending} onClick={clearAll}>
                Clear all
              </button>
            </div>
          </>
        )}
      </aside>
      <div className="chat">
        <div className="chat-top">
          <p className="muted">
            Ask about this project's tasks, risks, health or documents. Any change the assistant proposes only happens
            after you confirm it.
          </p>
          <button type="button" className="button small quiet history-toggle" aria-expanded={showHistory} onClick={() => setShowHistory((value) => !value)}>
            History{history.length > 0 ? ` (${history.length})` : ""}
          </button>
        </div>
        <div className="chat-log" aria-live="polite">
          {entries.length === 0 && !messages.isPending ? (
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
              {entry.role === "assistant" ? <RichText text={entry.text} /> : entry.text}
              {entry.steps && entry.steps.length > 0 ? <small>Looked at: {entry.steps.join(", ")}</small> : null}
              {entry.actions?.map(actionCard)}
            </div>
          ))}
          {chat.isPending ? <p className="muted">Thinking. A local model can take up to a minute.</p> : null}
        </div>
        {waiting.length > 0 ? (
          <div className="waiting">
            <h3>Waiting for your confirmation</h3>
            {waiting.map(actionCard)}
          </div>
        ) : null}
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
    </div>
  );
}
