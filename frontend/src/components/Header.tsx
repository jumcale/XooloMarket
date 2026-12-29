import { LayoutDashboard, LogOut, Menu, PlusCircle } from "lucide-react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { LanguageToggle } from "@/components/LanguageToggle";
import { mainNav } from "@/components/navItems";
import { NotificationBell } from "@/components/NotificationBell";
import { ThemeMenuItems, ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuth, type CurrentUser } from "@/features/auth/authContext";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";
import { cn } from "@/lib/utils";

function Logo() {
  const { t } = useLanguage();
  return (
    <Link to="/" className="mr-auto flex min-h-11 min-w-0 flex-col justify-center rounded-lg">
      <span className="text-lg leading-tight font-bold text-primary">XooloMarket</span>
      <span className="hidden truncate text-xs text-muted-foreground min-[400px]:block">
        {t("brand.tagline")}
      </span>
    </Link>
  );
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

function AccountMenu({ user }: { user: CurrentUser }) {
  const { t } = useLanguage();
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const letters = initials(user.full_name);

  const handleSignOut = () => {
    signOut().then(
      () => {
        toast.success(t("auth.signedOut"));
        void navigate("/");
      },
      (error: unknown) => toast.error(errorText(t, error)),
    );
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={`${letters}: ${t("nav.account")}`}>
          <span
            aria-hidden
            className="flex size-9 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground"
          >
            {letters}
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <div className="px-3 py-2">
          <p className="truncate font-medium">{user.full_name}</p>
          <p className="truncate text-xs text-muted-foreground">{user.email}</p>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/dashboard">
            <LayoutDashboard aria-hidden />
            {t("nav.dashboard")}
          </Link>
        </DropdownMenuItem>
        {/* Narrower screens have this in the main menu. */}
        <div className="hidden xl:block">
          <DropdownMenuSeparator />
          <ThemeMenuItems />
          <DropdownMenuSeparator />
        </div>
        <DropdownMenuItem onSelect={handleSignOut}>
          <LogOut aria-hidden />
          {t("auth.signOut")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Holds the links until 1280px: an admin's seven Somali links don't fit a narrower bar. */
function MobileMenu() {
  const { t } = useLanguage();
  const { user } = useAuth();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="xl:hidden" aria-label={t("nav.openMenu")}>
          <Menu aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-64">
        {mainNav(user?.role).map(({ to, label, icon: Icon }) => (
          <DropdownMenuItem key={to} asChild>
            <Link to={to}>
              <Icon aria-hidden />
              {t(label)}
            </Link>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <ThemeMenuItems />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Header() {
  const { t } = useLanguage();
  const { status, user } = useAuth();

  return (
    <header className="sticky top-0 z-40 border-b bg-card/95 pt-[env(safe-area-inset-top)] backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-0.5 px-4 lg:gap-2">
        <Logo />
        <nav aria-label={t("nav.main")} className="mr-2 hidden items-center xl:flex">
          {mainNav(user?.role).map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                cn(
                  "flex min-h-11 items-center rounded-lg px-2.5 text-sm font-medium whitespace-nowrap transition-colors hover:bg-accent hover:text-accent-foreground",
                  isActive ? "text-primary" : "text-muted-foreground",
                )
              }
            >
              {t(label)}
            </NavLink>
          ))}
        </nav>
        <LanguageToggle />
        <ThemeToggle className="hidden sm:inline-flex" />
        {user && <NotificationBell />}
        <Button asChild className="hidden lg:inline-flex">
          <Link to="/sell">
            <PlusCircle aria-hidden />
            {t("nav.sell")}
          </Link>
        </Button>
        {user && <AccountMenu user={user} />}
        {status === "signed_out" && (
          <Button asChild variant="outline" size="sm">
            <Link to="/login">{t("auth.signIn")}</Link>
          </Button>
        )}
        <MobileMenu />
      </div>
    </header>
  );
}
