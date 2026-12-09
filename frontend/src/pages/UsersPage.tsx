import { type FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { fetchCompanyUsers, inviteCompanyUser } from "@/api/auth";
import { extractApiError } from "@/api/client";
import {
  ActionNotice,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Select,
} from "@/components/ui/Primitives";
import { PREVIEW_USERS } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";

export default function UsersPage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode } = useAppStore();

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteDept, setInviteDept] = useState("Data Science");
  const [inviteRole, setInviteRole] = useState<"admin" | "manager" | "analyst" | "employee">("analyst");
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const usersQuery = useQuery({
    queryKey: ["company-users"],
    queryFn: () => fetchCompanyUsers(1, 50),
    enabled: Boolean(accessToken && !previewMode),
    retry: false,
  });

  const users = accessToken && !previewMode && usersQuery.data ? usersQuery.data : PREVIEW_USERS;

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    setNotice(null);
    if (!accessToken || previewMode) {
      setNotice({
        tone: "info",
        msg: `Preview invite validated for ${inviteEmail} (${inviteRole}). Sign in with an Admin account to persist invitations in PostgreSQL.`,
      });
      return;
    }

    setSubmitting(true);
    try {
      await inviteCompanyUser({
        email: inviteEmail,
        full_name: inviteName || inviteEmail.split("@")[0],
        department: inviteDept,
        role: inviteRole,
      });
      setNotice({ tone: "success", msg: `Invited ${inviteEmail} as ${inviteRole}.` });
      setInviteEmail("");
      setInviteName("");
      await queryClient.invalidateQueries({ queryKey: ["company-users"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">User & RBAC Management</h1>
        <p className="text-xs text-muted-foreground">
          Manage Admin, Manager, Analyst, and Employee permissions within your company tenant.
        </p>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Team Access" message={notice.msg} /> : null}
      {usersQuery.isError ? (
        <ActionNotice tone="warning" title="User Sync" message={extractApiError(usersQuery.error)} />
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-primary" /> Invite Team Member
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleInvite} className="grid gap-3 sm:grid-cols-5">
            <Input
              placeholder="Full name"
              value={inviteName}
              onChange={(e) => setInviteName(e.target.value)}
            />
            <Input
              type="email"
              placeholder="colleague@company.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              required
            />
            <Input
              placeholder="Department"
              value={inviteDept}
              onChange={(e) => setInviteDept(e.target.value)}
            />
            <Select
              value={inviteRole}
              onChange={(e) =>
                setInviteRole(e.target.value as "admin" | "manager" | "analyst" | "employee")
              }
            >
              <option value="admin">Admin</option>
              <option value="manager">Manager</option>
              <option value="analyst">Analyst</option>
              <option value="employee">Employee</option>
            </Select>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Inviting..." : "Send Invite"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Company Users ({users.length})</CardTitle>
          <CardDescription>Scoped strictly to your active organization via PostgreSQL RLS</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Department</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2">Verified</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b last:border-0">
                  <td className="py-3 pr-3 font-semibold">{u.fullName}</td>
                  <td className="py-3 pr-3 font-mono">{u.email}</td>
                  <td className="py-3 pr-3">{u.department}</td>
                  <td className="py-3 pr-3">
                    <Badge tone="info">{u.role}</Badge>
                  </td>
                  <td className="py-3">
                    <Badge tone={u.isVerified ? "success" : "warning"}>
                      {u.isVerified ? "Verified" : "Pending"}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
