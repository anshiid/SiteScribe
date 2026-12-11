import { Navigate, Route, Routes, useParams } from "react-router-dom";
import type { Role } from "./api";
import { RequireRole, useAuth } from "./auth";
import AcceptInvite from "./pages/AcceptInvite";
import Landing from "./pages/Landing";
import AiSettings from "./pages/AiSettings";
import Invitations from "./pages/Invitations";
import People from "./pages/People";
import Overview from "./pages/Overview";
import ProjectPage from "./pages/ProjectPage";
import { ROLES } from "./portals";

function LoginRoute() {
  const { portal } = useParams();
  const { user } = useAuth();
  if (!portal || !(ROLES as string[]).includes(portal)) return <Navigate to="/" replace />;
  const role = portal as Role;
  if (user && user.role === role) return <Navigate to={`/${role}`} replace />;
  return <Landing focus={role} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/:portal/login" element={<LoginRoute />} />
      <Route path="/accept-invite" element={<AcceptInvite />} />
      {ROLES.map((role) => (
        <Route
          key={role}
          path={`/${role}`}
          element={
            <RequireRole role={role}>
              <Overview />
            </RequireRole>
          }
        />
      ))}
      {ROLES.map((role) => (
        <Route
          key={`${role}-project`}
          path={`/${role}/projects/:projectId/:tab?`}
          element={
            <RequireRole role={role}>
              <ProjectPage />
            </RequireRole>
          }
        />
      ))}
      <Route path="/admin/people" element={<RequireRole role="admin"><People /></RequireRole>} />
      <Route path="/admin/ai-settings" element={<RequireRole role="admin"><AiSettings /></RequireRole>} />
      {(["admin", "manager"] as Role[]).map((role) => (
        <Route key={`${role}-invitations`} path={`/${role}/invitations`} element={<RequireRole role={role}><Invitations /></RequireRole>} />
      ))}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
