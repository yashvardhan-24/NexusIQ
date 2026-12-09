"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  ChevronRight,
  FileText,
  FlaskConical,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  MessageSquareText,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { fetchHealth } from "@/lib/api";
import {
  AuthSession,
  clearSession,
  getStoredSession,
  SESSION_CHANGE_EVENT,
} from "@/lib/auth";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  moduleTag?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/knowledge", label: "Knowledge AI", icon: MessageSquareText, moduleTag: "01" },
  { href: "/documents", label: "Documents", icon: FileText, moduleTag: "01" },
  { href: "/research", label: "Research AI", icon: FlaskConical, moduleTag: "02" },
  { href: "/agents", label: "Agent Studio", icon: Bot, moduleTag: "03" },
  { href: "/admin", label: "Admin & Org", icon: ShieldCheck, moduleTag: "04" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(true);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [session, setSession] = useState<AuthSession | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
  }, [darkMode]);

  useEffect(() => {
    setSession(getStoredSession());
    const syncSession = () => setSession(getStoredSession());
    window.addEventListener(SESSION_CHANGE_EVENT, syncSession);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, syncSession);
  }, []);

  useEffect(() => {
    let active = true;
    fetchHealth().then((res) => {
      if (active) setApiOnline(res?.status === "ok");
    });
    return () => {
      active = false;
    };
  }, []);

  if (pathname === "/login" || pathname.startsWith("/auth/")) {
    return <>{children}</>;
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r bg-card/60 lg:flex">
        <SidebarContent
          pathname={pathname}
          darkMode={darkMode}
          onToggleTheme={() => setDarkMode((prev) => !prev)}
          apiOnline={apiOnline}
        />
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-72 flex-col border-r bg-card">
            <div className="flex items-center justify-end p-2">
              <Button variant="ghost" size="icon" onClick={() => setMobileOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <SidebarContent
              pathname={pathname}
              darkMode={darkMode}
              onToggleTheme={() => setDarkMode((prev) => !prev)}
              apiOnline={apiOnline}
              onNavigate={() => setMobileOpen(false)}
            />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b bg-card/40 px-4 backdrop-blur-sm lg:px-6">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </Button>
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <span className="font-medium text-foreground">
                {session ? session.organization.name : "Acme Enterprise"}
              </span>
              <ChevronRight className="h-3.5 w-3.5" />
              <span className="capitalize">
                {pathname === "/" ? "Command Overview" : pathname.replace("/", "").replace("-", " ")}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Badge variant="restricted" className="hidden sm:inline-flex">
              <Lock className="h-3 w-3" />
              {session ? session.user.role : "RBAC Enforced"}
            </Badge>
            {session ? (
              <div className="flex items-center gap-2">
                <span className="hidden text-xs text-muted-foreground md:inline">
                  {session.user.full_name}
                </span>
                <Button variant="outline" size="sm" onClick={clearSession}>
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </Button>
              </div>
            ) : (
              <Link href="/login">
                <Button variant="outline" size="sm">
                  Sign In
                </Button>
              </Link>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}

function SidebarContent({
  pathname,
  darkMode,
  onToggleTheme,
  apiOnline,
  onNavigate,
}: {
  pathname: string;
  darkMode: boolean;
  onToggleTheme: () => void;
  apiOnline: boolean | null;
  onNavigate?: () => void;
}) {
  return (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-6">
        <Link href="/" className="flex items-center gap-2.5 px-2" onClick={onNavigate}>
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/15 text-primary ring-1 ring-primary/30">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">NexusIQ</div>
            <div className="text-[11px] text-muted-foreground">Enterprise Intelligence</div>
          </div>
        </Link>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                className={cn(
                  "flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-primary/15 text-primary"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                {item.moduleTag && (
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {item.moduleTag}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t pt-4">
        <div className="flex items-center justify-between rounded-md bg-muted/50 px-3 py-2 text-xs">
          <span className="flex items-center gap-2 text-muted-foreground">
            <Activity className="h-3.5 w-3.5" />
            Backend API
          </span>
          <span
            className={cn(
              "font-mono text-[11px] font-medium",
              apiOnline === true
                ? "text-emerald-400"
                : apiOnline === false
                  ? "text-amber-400"
                  : "text-muted-foreground",
            )}
          >
            {apiOnline === true ? "Online" : apiOnline === false ? "Preview Mode" : "Checking..."}
          </span>
        </div>

        <Button
          variant="outline"
          size="sm"
          className="w-full justify-between"
          onClick={onToggleTheme}
        >
          <span>{darkMode ? "Dark Workspace" : "Light Workspace"}</span>
          {darkMode ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
        </Button>
      </div>
    </div>
  );
}
