import { Link } from "react-router-dom";

export function Brand() {
  return (
    <Link to="/" className="brand">
      <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
        <rect x="1.5" y="9" width="27" height="12" rx="6" fill="#cfe2de" stroke="currentColor" strokeWidth="2" />
        <circle cx="15" cy="15" r="4" fill="#17696e" stroke="currentColor" strokeWidth="1.5" />
      </svg>
      SiteScribe
    </Link>
  );
}
