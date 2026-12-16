import { useState } from "react";
import { Link } from "react-router-dom";
import type { Role } from "../api";
import { useAuth } from "../auth";
import { Brand } from "../components/Brand";
import { DocumentDemo } from "../components/DocumentDemo";
import { Intro } from "../components/Intro";
import { SignInPanel } from "../components/SignInPanel";
import { TerrainBackground } from "../components/TerrainBackground";

const STEPS = [
  {
    title: "Add your documents",
    text: "Upload meeting notes, site reports, scanned pages or meeting audio. Everything is read on your own machine.",
  },
  {
    title: "Review what it finds",
    text: "Tasks, deadlines, owners, risks and dependencies appear as suggestions, each with the sentence it came from. Nothing counts until a manager confirms it.",
  },
  {
    title: "Act on what matters",
    text: "See what is late, blocked or at risk, check the health score and the reasons behind it, and ask questions that come back with citations.",
  },
];

export default function Landing({ focus }: { focus?: Role }) {
  const { user } = useAuth();
  const [ready, setReady] = useState(false);
  const [panel, setPanel] = useState<{ open: boolean; role: Role | null }>({
    open: Boolean(focus),
    role: focus ?? null,
  });
  const openPanel = () => setPanel((current) => ({ ...current, open: true }));
  const closePanel = () => setPanel({ open: false, role: null });

  const action = (className: string) =>
    user ? (
      <Link className={className} to={`/${user.role}`}>
        Open my dashboard
      </Link>
    ) : (
      <button type="button" className={className} onClick={openPanel}>
        Sign in
      </button>
    );

  return (
    <div className={`landing${ready ? " is-ready" : ""}`}>
      <TerrainBackground />
      <Intro onLeave={() => setReady(true)} />
      <div className="landing-main">
        <header className="topbar">
          <Brand />
          {action("pill pill-line")}
        </header>
        <section className="hero">
          <div className="hero-copy">
            <h1>Watch every project rise on schedule.</h1>
            <p className="lede">
              SiteScribe reads meeting notes and site documents, finds the tasks, risks and delays hiding in
              them, and shows what needs attention first.
            </p>
            <div className="hero-actions">{action("pill pill-solid")}</div>
          </div>
          <DocumentDemo />
        </section>
      </div>
      <section className="how">
        <div className="how-inner">
          <h2>From a pile of documents to a clear picture.</h2>
          <ol className="steps">
            {STEPS.map((step, index) => (
              <li key={step.title}>
                <span className="step-n">{index + 1}</span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
      <section className="closing">
        <div className="closing-inner">
          <h2>Bring your next meeting notes.</h2>
          {action("pill pill-gold")}
          <p>Accounts are created by invitation. Ask your administrator if you need one.</p>
        </div>
      </section>
      {panel.open ? (
        <SignInPanel
          role={panel.role}
          onRole={(role) => setPanel((current) => ({ ...current, role }))}
          onClose={closePanel}
        />
      ) : null}
    </div>
  );
}
