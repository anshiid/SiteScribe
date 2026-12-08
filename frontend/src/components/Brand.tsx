import { Link } from "react-router-dom";

export function Brand() {
  return (
    <Link to="/" className="brand">
      <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
        <rect x="3" y="15" width="6" height="12" fill="currentColor" />
        <rect x="12" y="9" width="6" height="18" fill="currentColor" />
        <rect x="21" y="3" width="6" height="24" fill="currentColor" />
        <rect x="21" y="3" width="6" height="6" fill="#ff6b5b" />
      </svg>
      SiteScribe
    </Link>
  );
}
