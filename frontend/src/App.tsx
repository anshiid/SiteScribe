import { Navigate, Route, Routes } from "react-router-dom";
import { RequireRole } from "./auth";
import AcceptInvite from "./pages/AcceptInvite";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Overview from "./pages/Overview";
import { ROLES } from "./portals";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/:portal/login" element={<Login />} />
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
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
