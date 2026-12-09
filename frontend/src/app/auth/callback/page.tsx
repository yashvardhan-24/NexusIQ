"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { exchangeGoogleOAuth } from "@/lib/auth";

function CallbackInner() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    const oauthErr = searchParams.get("error");
    if (oauthErr) {
      setError(`Google OAuth error: ${oauthErr}`);
      return;
    }
    if (!code || !state) {
      setError("Missing OAuth authorization code or state parameter.");
      return;
    }
    exchangeGoogleOAuth(code, state)
      .then(() => router.replace("/"))
      .catch((err) => setError(err instanceof Error ? err.message : "OAuth sign-in failed."));
  }, [searchParams, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Completing Google SSO...</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {error ? (
            <>
              <p className="text-rose-400">{error}</p>
              <Link href="/login" className="text-primary underline">
                Return to Sign In
              </Link>
            </>
          ) : (
            <div className="flex items-center gap-2 text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Verifying identity and issuing session...
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function OAuthCallbackPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading...</div>}>
      <CallbackInner />
    </Suspense>
  );
}
