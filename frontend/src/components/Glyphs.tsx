import type { Role } from "../api";

// Small role drawings for the login passes.
export function RoleGlyph({ role }: { role: Role }) {
  return (
    <svg className="glyph" viewBox="0 0 64 64" width="56" height="56" aria-hidden="true">
      {role === "admin" ? (
        <>
          <rect x="10" y="30" width="38" height="24" fill="#14213D" />
          <rect x="6" y="24" width="46" height="8" fill="#FF6B5B" />
          <rect x="34" y="40" width="8" height="14" fill="#F4EDE0" />
          <rect x="16" y="38" width="10" height="8" fill="#F4EDE0" />
          <line x1="56" y1="10" x2="56" y2="54" stroke="#14213D" strokeWidth="2.5" />
          <polygon points="56,10 40,15 56,21" fill="#FF6B5B" />
        </>
      ) : role === "manager" ? (
        <>
          <rect x="14" y="8" width="5" height="46" fill="#14213D" />
          <rect x="6" y="8" width="46" height="5" fill="#14213D" />
          <rect x="40" y="13" width="12" height="8" fill="#FF6B5B" />
          <line x1="26" y1="13" x2="26" y2="36" stroke="#14213D" strokeWidth="2" />
          <rect x="22" y="36" width="8" height="7" fill="#FF6B5B" />
          <rect x="8" y="54" width="44" height="4" fill="#14213D" />
        </>
      ) : (
        <>
          <path d="M10 42 A22 22 0 0 1 54 42 Z" fill="#14213D" />
          <rect x="5" y="40" width="54" height="7" rx="3.5" fill="#14213D" />
          <rect x="28" y="16" width="8" height="26" fill="#FF6B5B" />
        </>
      )}
    </svg>
  );
}
