export const STATUS_LABEL: Record<string, string> = {
  green: "On track",
  amber: "At risk",
  red: "Off track",
  no_data: "No data yet",
};

export function cap(text: string): string {
  const spaced = text.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}
