import type { Role } from "./api";

export const ROLES: Role[] = ["admin", "manager", "member"];

export const PORTALS: Record<Role, { name: string; short: string; blurb: string }> = {
  admin: {
    name: "Administrators",
    short: "Administrator",
    blurb: "Manage people, projects and AI settings.",
  },
  manager: {
    name: "Project managers",
    short: "Project manager",
    blurb: "Run projects, review what the AI finds and keep work moving.",
  },
  member: {
    name: "Team members",
    short: "Team member",
    blurb: "See your tasks and ask questions about your project.",
  },
};
