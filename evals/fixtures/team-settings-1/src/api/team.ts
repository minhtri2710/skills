export type Role = "owner" | "admin" | "member";
export type Member = { id: string; name: string; email: string; role: Role };

export const listMembers = (teamId: string): Promise<Member[]> => fetch("/api/teams/" + teamId + "/members").then((r) => r.json());
export const invite = (teamId: string, email: string, role: Role) =>
  fetch("/api/teams/" + teamId + "/invites", { method: "POST", body: JSON.stringify({ email, role }) });
export const deleteTeam = (teamId: string) => fetch("/api/teams/" + teamId, { method: "DELETE" });
