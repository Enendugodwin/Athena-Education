"use client";

import {
  Accessibility,
  BarChart3,
  BookOpen,
  Boxes,
  Building2,
  CalendarCheck,
  ClipboardList,
  ClipboardCheck,
  Cpu,
  Globe2,
  GraduationCap,
  LayoutDashboard,
  Languages,
  LifeBuoy,
  ListChecks,
  LogOut,
  Menu,
  MessagesSquare,
  Recycle,
  Settings,
  Sparkles,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";

import { A11yQuickBar } from "@/components/a11y-quick-bar";
import { OfflineIndicator } from "@/components/offline-indicator";
import { Button } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { cn, initials } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  roles: Role[];
}

const NAV: NavItem[] = [
  { href: "/student", label: "Dashboard", icon: LayoutDashboard, roles: ["student"] },
  { href: "/student/lessons", label: "My lessons", icon: BookOpen, roles: ["student"] },
  { href: "/student/messages", label: "Messages", icon: MessagesSquare, roles: ["student"] },
  { href: "/student/tutor", label: "AI tutor", icon: Sparkles, roles: ["student"] },
  { href: "/student/progress", label: "My progress", icon: BarChart3, roles: ["student"] },
  { href: "/student/accessibility", label: "My accessibility", icon: Accessibility, roles: ["student"] },
  { href: "/student/offline", label: "Offline lessons", icon: WifiOff, roles: ["student"] },

  { href: "/teacher", label: "Dashboard", icon: LayoutDashboard, roles: ["teacher"] },
  { href: "/teacher/lessons", label: "Lessons", icon: BookOpen, roles: ["teacher"] },
  { href: "/teacher/studio", label: "Lesson studio", icon: Sparkles, roles: ["teacher"] },
  { href: "/teacher/classes", label: "Classes", icon: GraduationCap, roles: ["teacher"] },
  { href: "/teacher/students", label: "Learners", icon: Users, roles: ["teacher"] },
  { href: "/teacher/messages", label: "Messages", icon: MessagesSquare, roles: ["teacher"] },
  { href: "/teacher/attendance", label: "Attendance", icon: CalendarCheck, roles: ["teacher"] },
  { href: "/teacher/assessments", label: "Assessment review", icon: ClipboardCheck, roles: ["teacher"] },
  { href: "/education", label: "Education intelligence", icon: Globe2, roles: ["teacher", "school_admin", "platform_admin"] },
  { href: "/teacher/translations", label: "Translations", icon: Languages, roles: ["teacher"] },
  { href: "/teacher/performance", label: "Performance", icon: BarChart3, roles: ["teacher"] },

  { href: "/admin", label: "Overview", icon: LayoutDashboard, roles: ["school_admin"] },
  { href: "/admin/classes", label: "Classes", icon: GraduationCap, roles: ["school_admin"] },
  { href: "/teacher/attendance", label: "Attendance", icon: CalendarCheck, roles: ["school_admin"] },
  { href: "/admin/people", label: "People", icon: Users, roles: ["school_admin"] },
  { href: "/admin/inventory", label: "Inventory", icon: Boxes, roles: ["school_admin"] },
  { href: "/admin/transfers", label: "Redistribution", icon: Recycle, roles: ["school_admin"] },
  { href: "/admin/sustainability", label: "Sustainability", icon: ClipboardList, roles: ["school_admin"] },

  { href: "/platform", label: "Overview", icon: LayoutDashboard, roles: ["platform_admin"] },
  { href: "/platform/schools", label: "Schools", icon: Building2, roles: ["platform_admin"] },
  { href: "/platform/users", label: "Users", icon: Users, roles: ["platform_admin"] },
  { href: "/platform/languages", label: "Languages", icon: Languages, roles: ["platform_admin"] },
  { href: "/platform/providers", label: "AI providers", icon: Cpu, roles: ["platform_admin"] },
  { href: "/platform/jobs", label: "Jobs", icon: ListChecks, roles: ["platform_admin"] },
  { href: "/platform/audit", label: "Audit log", icon: ClipboardList, roles: ["platform_admin"] },
];

const ROLE_LABEL: Record<Role, string> = {
  student: "Learner",
  teacher: "Teacher",
  school_admin: "School administrator",
  platform_admin: "Platform administrator",
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const { me, loading, signOut } = useAuth();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = React.useState(false);

  React.useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  if (loading || !me) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <p className="text-sm text-muted" role="status">
          Loading your workspace…
        </p>
      </div>
    );
  }

  const items = NAV.filter((item) => item.roles.includes(me.role));
  const schoolName =
    me.memberships.find((m) => m.school_id === me.active_school_id)?.school_name ??
    (me.is_platform_admin ? "ATHENA platform" : "Your school");

  return (
    <div className="min-h-dvh lg:flex">
      <a href="#main" className="skip-link">
        Skip to main content
      </a>

      <aside
        className={cn(
          "no-print fixed inset-y-0 left-0 z-40 w-72 shrink-0 border-r border-line bg-white transition-transform lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
        aria-label="Main navigation"
      >
        <div className="flex h-full flex-col">
          <div className="flex items-center justify-between border-b border-line px-5 py-4">
            <Link href={items[0]?.href ?? "/"} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white"
              >
                A
              </span>
              <span>
                <span className="block text-base font-semibold leading-tight text-ink">ATHENA</span>
                <span className="block text-xs text-muted">Inclusive learning</span>
              </span>
            </Link>
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" aria-hidden />
            </Button>
          </div>

          <div className="border-b border-line px-5 py-3">
            <p className="text-xs uppercase tracking-wide text-muted">{ROLE_LABEL[me.role]}</p>
            <p className="truncate text-sm font-medium text-ink">{schoolName}</p>
          </div>

          <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Sections">
            <ul className="space-y-1">
              {items.map((item) => {
                const active =
                  pathname === item.href ||
                  (item.href !== "/" && pathname.startsWith(`${item.href}/`));
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium",
                        active
                          ? "bg-brand-50 text-brand-700"
                          : "text-slate-700 hover:bg-slate-100",
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden />
                      <span>{item.label}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>

          <div className="border-t border-line px-3 py-3">
            <div className="mb-2 flex items-center gap-2 px-2">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-200 text-xs font-semibold text-slate-700"
              >
                {initials(me.user.full_name)}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-ink">{me.user.full_name}</p>
                <p className="truncate text-xs text-muted">{me.user.email}</p>
              </div>
            </div>
            <Button variant="ghost" size="sm" className="w-full justify-start" onClick={signOut}>
              <LogOut className="h-4 w-4" aria-hidden />
              Sign out
            </Button>
          </div>
        </div>
      </aside>

      {mobileOpen ? (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          aria-label="Close navigation overlay"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-line bg-white/90 px-4 py-3 backdrop-blur lg:px-8">
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" aria-hidden />
            </Button>
            <p className="text-sm text-muted">
              {me.role === "student" ? "Learning workspace" : "ATHENA workspace"}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <OfflineIndicator />
            <A11yQuickBar />
          </div>
        </header>

        <main id="main" className="min-w-0 flex-1 px-4 py-6 lg:px-8">
          {children}
        </main>

        <footer className="no-print border-t border-line px-4 py-4 text-xs text-muted lg:px-8">
          <p className="flex flex-wrap items-center gap-2">
            <LifeBuoy className="h-3.5 w-3.5" aria-hidden />
            ATHENA · accessibility and language settings apply to this device.
            <Link href="/accessibility-statement" className="underline">
              Accessibility statement
            </Link>
          </p>
        </footer>
      </div>
    </div>
  );
}
