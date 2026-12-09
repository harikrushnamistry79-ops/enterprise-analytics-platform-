import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, KeyRound, Lock } from "lucide-react";
import {
  forgotPassword,
  loginAccount,
  mapBackendUser,
  resetPassword,
  verifyEmailToken,
} from "@/api/auth";
import { extractApiError } from "@/api/client";
import {
  ActionNotice,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
} from "@/components/ui/Primitives";
import { useAppStore } from "@/store/useAppStore";

export default function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { setAuthSession, setPreviewMode } = useAppStore();

  const [email, setEmail] = useState("admin@apexdemo.local");
  const [password, setPassword] = useState("");
  const [forgotMode, setForgotMode] = useState(false);
  const [resetToken, setResetToken] = useState(searchParams.get("reset_token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const verifyToken = searchParams.get("verify_token");
    if (verifyToken) {
      verifyEmailToken(verifyToken)
        .then((res) => setStatusMessage(res.message))
        .catch((err) => setError(extractApiError(err)));
    }
  }, [searchParams]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMessage(null);
    setLoading(true);

    try {
      if (resetToken) {
        const res = await resetPassword({ token: resetToken, new_password: newPassword });
        setStatusMessage(res.message);
        setResetToken("");
        setForgotMode(false);
        return;
      }

      if (forgotMode) {
        const res = await forgotPassword(email);
        setStatusMessage(res.message);
        return;
      }

      const data = await loginAccount({ email, password });
      setAuthSession({
        accessToken: data.tokens.access_token,
        refreshToken: data.tokens.refresh_token,
        user: mapBackendUser(data.user),
        company: data.company,
        permissions: data.user.permissions ?? [],
      });

      if (data.company.status === "onboarding") {
        navigate("/onboarding");
      } else {
        navigate("/dashboard");
      }
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-md space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>

        <Card>
          <CardHeader>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
              {forgotMode || resetToken ? <KeyRound className="h-5 w-5" /> : <Lock className="h-5 w-5" />}
            </div>
            <CardTitle>
              {resetToken
                ? "Set New Password"
                : forgotMode
                  ? "Reset Your Password"
                  : "Sign In to DataPulse"}
            </CardTitle>
            <CardDescription>
              {resetToken
                ? "Enter your reset token and choose a new password."
                : forgotMode
                  ? "Enter your account email to receive a password reset link."
                  : "Tenant-isolated authentication with Argon2id & JWT RBAC."}
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {error ? <ActionNotice tone="warning" title="Auth Error" message={error} /> : null}
            {statusMessage ? (
              <ActionNotice tone="success" title="Status" message={statusMessage} />
            ) : null}

            <form onSubmit={handleSubmit} className="space-y-3">
              {!resetToken ? (
                <div>
                  <label className="mb-1 block text-xs font-medium">Work Email</label>
                  <Input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@company.com"
                    required
                  />
                </div>
              ) : (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-medium">Reset Token</label>
                    <Input
                      value={resetToken}
                      onChange={(e) => setResetToken(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">New Password</label>
                    <Input
                      type="password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      required
                    />
                  </div>
                </>
              )}

              {!forgotMode && !resetToken ? (
                <div>
                  <label className="mb-1 block text-xs font-medium">Password</label>
                  <Input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    required
                  />
                </div>
              ) : null}

              <Button type="submit" className="w-full" disabled={loading}>
                {loading
                  ? "Processing..."
                  : resetToken
                    ? "Update Password"
                    : forgotMode
                      ? "Send Reset Link"
                      : "Sign In"}
              </Button>
            </form>

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => {
                  setForgotMode(!forgotMode);
                  setResetToken("");
                  setError(null);
                  setStatusMessage(null);
                }}
                className="text-primary hover:underline"
              >
                {forgotMode || resetToken ? "Back to Sign In" : "Forgot password?"}
              </button>
              <Link to="/register" className="text-muted-foreground hover:text-foreground">
                Create organization
              </Link>
            </div>

            <div className="border-t pt-4">
              <Button
                type="button"
                variant="outline"
                className="w-full"
                onClick={() => {
                  setPreviewMode(true);
                  navigate("/dashboard");
                }}
              >
                Enter Interactive Preview Workspace
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
