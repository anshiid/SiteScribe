import { type FormEvent, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { cap } from "../labels";
import type { DocumentItem, Run } from "../types2";

const STEPS = [
  { path: "extract-tasks", label: "tasks" },
  { path: "extract-risks", label: "risks" },
  { path: "extract-dependencies", label: "links between tasks" },
];

function fileSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function DocumentsTab({ projectId, isManager }: { projectId: number; isManager: boolean }) {
  const queryClient = useQueryClient();
  const base = `/api/v1/projects/${projectId}`;
  const documents = useQuery({
    queryKey: ["documents", projectId],
    queryFn: () => api<DocumentItem[]>(`${base}/documents`),
    refetchInterval: (query) =>
      query.state.data?.some((item) => item.status === "pending" || item.status === "processing") ? 3000 : false,
  });

  const [file, setFile] = useState<File | null>(null);
  const [docType, setDocType] = useState("document");
  const [meetingDate, setMeetingDate] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [progress, setProgress] = useState("");
  const [summary, setSummary] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const upload = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("file", file as File);
      form.append("doc_type", docType);
      return api<DocumentItem>(`${base}/documents`, { method: "POST", body: form });
    },
    onSuccess: () => {
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      queryClient.invalidateQueries({ queryKey: ["documents", projectId] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => api<void>(`${base}/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents", projectId] }),
  });

  async function waitForRun(documentId: number): Promise<Run> {
    for (let attempt = 0; attempt < 200; attempt++) {
      await sleep(3000);
      const runs = await api<Run[]>(`${base}/extraction-runs?document_id=${documentId}`);
      if (runs.length > 0 && runs[0].status !== "running") return runs[0];
    }
    throw new Error("The AI is taking too long. Check again in a few minutes.");
  }

  async function analyse(document: DocumentItem) {
    setBusy(document.id);
    setSummary(null);
    setProblem(null);
    const found: string[] = [];
    try {
      for (const [index, step] of STEPS.entries()) {
        setProgress(`Finding ${step.label} (${index + 1} of ${STEPS.length}). This can take a minute or two.`);
        const body: Record<string, string> = { provider: "auto" };
        if (step.path === "extract-tasks" && meetingDate) body.reference_date = meetingDate;
        await api<Run>(`${base}/documents/${document.id}/${step.path}`, { method: "POST", body: JSON.stringify(body) });
        const run = await waitForRun(document.id);
        if (run.status === "failed") throw new Error(run.error ?? "The AI run failed.");
        found.push(`${run.tasks_found} ${step.label}`);
      }
      setSummary(`Found ${found.join(", ")}. Review them in the Review tab before they count.`);
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : "Something went wrong.");
    } finally {
      setBusy(null);
      setProgress("");
      queryClient.invalidateQueries();
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (file) upload.mutate();
  }

  const list = documents.data ?? [];
  return (
    <div>
      <form className="formbar" onSubmit={submit}>
        <div className="field">
          <label htmlFor="doc-file">File (PDF, Word, text, Markdown or meeting audio)</label>
          <input id="doc-file" ref={fileInput} type="file" accept=".pdf,.docx,.txt,.md,.mp3,.wav,.m4a,.ogg,.flac,.webm" onChange={(e) => {
            const chosen = e.target.files?.[0] ?? null;
            setFile(chosen);
            if (chosen && /\.(mp3|wav|m4a|ogg|flac|webm)$/i.test(chosen.name)) setDocType("meeting_notes");
          }} />
        </div>
        <div className="field">
          <label htmlFor="doc-type">Kind</label>
          <select id="doc-type" className="select" value={docType} onChange={(e) => setDocType(e.target.value)}>
            <option value="document">Document</option>
            <option value="meeting_notes">Meeting notes</option>
          </select>
        </div>
        <button type="submit" className="button" disabled={!file || upload.isPending}>
          {upload.isPending ? "Uploading" : "Upload"}
        </button>
        {isManager ? (
          <div className="field">
            <label htmlFor="meeting-date">Meeting date for deadlines (optional)</label>
            <input id="meeting-date" type="date" value={meetingDate} onChange={(e) => setMeetingDate(e.target.value)} />
          </div>
        ) : null}
      </form>

      {upload.isError ? (
        <p className="error" role="alert">
          {upload.error.message}
        </p>
      ) : null}
      {remove.isError ? (
        <p className="error" role="alert">
          {remove.error.message}
        </p>
      ) : null}
      {progress ? (
        <p className="notice" role="status">
          {progress}
        </p>
      ) : null}
      {summary ? (
        <p className="notice" role="status">
          {summary}
        </p>
      ) : null}
      {problem ? (
        <p className="error" role="alert">
          {problem}
        </p>
      ) : null}

      {documents.isPending ? <p className="empty">Loading documents</p> : null}
      {documents.isError ? (
        <p className="error" role="alert">
          {documents.error.message}
        </p>
      ) : null}
      {documents.data && list.length === 0 ? <p className="empty">No documents yet. Upload meeting notes or a site report.</p> : null}

      {list.length > 0 ? (
        <ul className="rows">
          {list.map((item) => (
            <li key={item.id}>
              <span className={`chip chip-doc-${item.status}`}>{cap(item.status)}</span>
              <div>
                <h3>{item.filename}</h3>
                <p className="muted">
                  {cap(item.doc_type)}, {fileSize(item.size_bytes)}
                  {item.status === "ready"
                    ? `, ${item.chunk_count} passages${item.page_count ? `, ${item.page_count} pages` : ""}`
                    : ""}
                </p>
                {item.error ? <p className="error">{item.error}</p> : null}
              </div>
              {isManager ? (
                <div className="row-actions">
                  <button type="button" className="button" disabled={item.status !== "ready" || busy !== null} onClick={() => analyse(item)}>
                    {busy === item.id ? "Analysing" : "Analyse with AI"}
                  </button>
                  <button
                    type="button"
                    className="button-ghost"
                    disabled={busy === item.id || remove.isPending}
                    onClick={() => {
                      if (window.confirm("Delete this document? Tasks and risks you already confirmed will stay.")) {
                        remove.mutate(item.id);
                      }
                    }}
                  >
                    Delete
                  </button>
                </div>
              ) : (
                <span />
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
