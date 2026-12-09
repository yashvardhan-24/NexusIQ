"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Building2, KeyRound, Lock, Mail, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  acceptInvitation,
  completePasswordReset,
  fetchGoogleOAuthUrl,
  loginUser,
  registerOrganization,
  requestPasswordReset,
} from "@/lib/auth";

type AuthMode = "login" | "register" | "forgot" | "accept-invite" | "reset-password";

function LoginInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const inviteToken = searchParams.get("invite") ?? "";
  const resetToken = searchParams.get("reset") ?? "";

  const [mode, setMode] = useState<AuthMode>("login");
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("acme");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (inviteToken) setMode("accept-invite");
    else if (resetToken) setMode("reset-password");
  }, [inviteToken, resetToken]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      if (mode === "login") {
        await loginUser({ org_slug: orgSlug, email, password });
        router.push("/");
      } else if (mode === "register") {
        await registerOrganization({
          org_name: orgName,
          org_slug: orgSlug,
          full_name: fullName,
          email,
          password,
        });
        router.push("/");
      } else if (mode === "accept-invite") {
        await acceptInvitation({ token: inviteToken, full_name: fullName, password });
        router.push("/");
      } else if (mode === "forgot") {
        const msg = await requestPasswordReset(orgSlug, email);
        setNotice(msg);
      } else if (mode === "reset-password") {
        const msg = await completePasswordReset(resetToken, password);
        setNotice(msg);
        setMode("login");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSSO = async () => {
    setError(null);
    if (!orgSlug.trim()) {
      setError("Enter your Workspace Slug before continuing with Google.");
      return;
    }
    try {
      const res = await fetchGoogleOAuthUrl(orgSlug.trim());
      if (!res.configured || !res.url) {
        setError(
          "Google OAuth is not configured yet. Add GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in .env.",
        );
        return;
      }
      window.location.href = res.url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not initiate Google SSO.");
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background p-4">
      <div className="w-full max-w-md space-y-4">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Workspace
        </Link>

        <Card>
          <CardHeader className="space-y-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary ring-1 ring-primary/30">
              <Sparkles className="h-5 w-5" />
            </div>
            <CardTitle className="text-xl">
              {mode === "register"
                ? "Create Organization Workspace"
                : mode === "accept-invite"
                  ? "Accept Workspace Invitation"
                  : mode === "forgot"
                    ? "Reset Your Password"
                    : mode === "reset-password"
                      ? "Choose a New Password"
                      : "Sign in to NexusIQ"}
            </CardTitle>
            <CardDescription>
              Enterprise workspace authentication with Argon2id, JWT, and Google SSO.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {(mode === "login" || mode === "register") && (
              <div className="grid grid-cols-2 gap-2 rounded-md bg-muted p-1">
                <button
                  type="button"
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className={`rounded py-1.5 text-xs font-medium transition-colors ${
                    mode === "login"
                      ? "bg-card text-foreground shadow-sm"
                      : "text-muted-foreground"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className={`rounded py-1.5 text-xs font-medium transition-colors ${
                    mode === "register"
                      ? "bg-card text-foreground shadow-sm"
                      : "text-muted-foreground"
                  }`}
                >
                  New Organization
                </button>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-3.5">
              {mode === "register" && (
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="orgName">
                    Organization Name
                  </label>
                  <Input
                    id="orgName"
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Acme Enterprise"
                  />
                </div>
              )}

              {(mode === "register" || mode === "accept-invite") && (
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="fullName">
                    Full Name
                  </label>
                  <Input
                    id="fullName"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Elena Vance"
                  />
                </div>
              )}

              {(mode === "login" || mode === "register" || mode === "forgot") && (
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="orgSlug">
                    Workspace Slug
                  </label>
                  <Input
                    id="orgSlug"
                    required
                    value={orgSlug}
                    onChange={(e) => setOrgSlug(e.target.value)}
                    placeholder="acme"
                  />
                </div>
              )}

              {(mode === "login" || mode === "register" || mode === "forgot") && (
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="email">
                    Work Email
                  </label>
                  <Input
                    id="email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@company.com"
                  />
                </div>
              )}

              {mode !== "forgot" && (
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="password">
                    {mode === "reset-password" ? "New Password" : "Password"}
                  </label>
                  <Input
                    id="password"
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                  />
                </div>
              )}

              {notice && (
                <p className="rounded-md border border-primary/40 bg-primary/10 p-2.5 text-xs text-primary">
                  {notice}
                </p>
              )}
              {error && (
                <p className="rounded-md border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-400">
                  {error}
                </p>
              )}

              <Button type="submit" className="w-full" disabled={loading}>
                {mode === "register" ? (
                  <Building2 className="h-4 w-4" />
                ) : mode === "forgot" ? (
                  <Mail className="h-4 w-4" />
                ) : mode === "reset-password" ? (
                  <KeyRound className="h-4 w-4" />
                ) : (
                  <Lock className="h-4 w-4" />
                )}
                {loading
                  ? "Processing..."
                  : mode === "login"
                    ? "Sign In"
                    : mode === "register"
                      ? "Create Workspace"
                      : mode === "accept-invite"
                        ? "Complete Registration"
                        : mode === "forgot"
                          ? "Send Reset Link"
                          : "Update Password"}
              </Button>
            </form>

            {mode === "login" && (
              <>
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => {
                      setMode("forgot");
                      setError(null);
                    }}
                    className="text-xs text-muted-foreground hover:text-primary"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="border-t pt-3">
                  <Button type="button" variant="outline" className="w-full" onClick={handleGoogleSSO}>
                    Continue with Google SSO
                  </Button>
                </div>
              </>
            )}

            {mode === "forgot" && (
              <button
                type="button"
                onClick={() => setMode("login")}
                className="w-full text-center text-xs text-muted-foreground hover:text-foreground"
              >
                Back to Sign In
              </button>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading...</div>}>
      <LoginInner />
    </Suspense>
  );
}
