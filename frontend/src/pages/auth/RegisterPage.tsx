import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, UserPlus } from "lucide-react";
import { registerAccount } from "@/api/auth";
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
  Select,
} from "@/components/ui/Primitives";
import { INDUSTRIES } from "@/data/previewData";
import type { IndustryType } from "@/types/platform";

export default function RegisterPage() {
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [industry, setIndustry] = useState<IndustryType>("retail_ecommerce");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const passwordScore =
    (password.length >= 8 ? 1 : 0) +
    (/[A-Z]/.test(password) ? 1 : 0) +
    (/[0-9]/.test(password) ? 1 : 0) +
    (/[^A-Za-z0-9]/.test(password) ? 1 : 0);

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (passwordScore < 3) {
      setError("Use at least 8 characters with uppercase, lowercase, and a number.");
      return;
    }

    setLoading(true);
    try {
      const res = await registerAccount({
        full_name: fullName,
        email,
        password,
        company_name: companyName,
        industry,
      });
      setSuccessMessage(res.message);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-lg space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>

        <Card>
          <CardHeader>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <UserPlus className="h-5 w-5" />
            </div>
            <CardTitle>Create Enterprise Account</CardTitle>
            <CardDescription>
              Provision a new isolated company workspace and administrator account.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {error ? <ActionNotice tone="warning" title="Registration Error" message={error} /> : null}
            {successMessage ? (
              <div className="space-y-4">
                <ActionNotice tone="success" title="Account Created" message={successMessage} />
                <Button className="w-full" onClick={() => navigate("/login")}>
                  Proceed to Sign In
                </Button>
              </div>
            ) : (
              <form onSubmit={handleRegister} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Full Name</label>
                    <Input
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Aarav Sharma"
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">Work Email</label>
                    <Input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="aarav@company.com"
                      required
                    />
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Company Name</label>
                    <Input
                      value={companyName}
                      onChange={(e) => setCompanyName(e.target.value)}
                      placeholder="Apex Retail Corp"
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">Industry</label>
                    <Select
                      className="w-full"
                      value={industry}
                      onChange={(e) => setIndustry(e.target.value as IndustryType)}
                    >
                      {INDUSTRIES.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.label}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium">Password</label>
                  <Input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 8 chars, mixed case, number"
                    required
                  />
                  <div className="mt-1.5 flex gap-1">
                    {[1, 2, 3, 4].map((level) => (
                      <div
                        key={level}
                        className={`h-1.5 flex-1 rounded-full ${
                          passwordScore >= level ? "bg-emerald-500" : "bg-muted"
                        }`}
                      />
                    ))}
                  </div>
                </div>

                <Button type="submit" className="w-full" disabled={loading}>
                  {loading ? "Creating Workspace..." : "Create Workspace"}
                </Button>
              </form>
            )}

            <p className="text-center text-xs text-muted-foreground">
              Already registered?{" "}
              <Link to="/login" className="text-primary hover:underline">
                Sign in here
              </Link>
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
