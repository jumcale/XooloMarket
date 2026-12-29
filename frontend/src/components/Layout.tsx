import { FlaskConical } from "lucide-react";
import { useTheme } from "next-themes";
import { Outlet, useNavigation } from "react-router-dom";
import { Toaster } from "sonner";

import { BottomNav } from "@/components/BottomNav";
import { Header } from "@/components/Header";
import { ScrollToTop } from "@/components/ScrollToTop";
import { useLanguage } from "@/i18n/useLanguage";

function Footer() {
  const { t } = useLanguage();
  return (
    <footer className="border-t bg-card">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
        <p>{t("footer.about")}</p>
        <p className="flex items-center gap-2 font-medium text-foreground">
          <FlaskConical aria-hidden className="size-4 shrink-0" />
          {t("footer.demo")}
        </p>
      </div>
    </footer>
  );
}

export function Layout() {
  const { t } = useLanguage();
  const { resolvedTheme } = useTheme();
  const loadingPage = useNavigation().state === "loading";
  return (
    // The padding keeps the footer clear of the fixed bottom tabs on phones.
    <div className="flex min-h-dvh flex-col pb-[calc(4rem+env(safe-area-inset-bottom))] lg:pb-0">
      <ScrollToTop />
      {loadingPage && (
        <div
          role="progressbar"
          aria-label={t("common.loading")}
          className="fixed inset-x-0 top-0 z-50 h-1 bg-primary motion-safe:animate-pulse"
        />
      )}
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-3 focus:text-primary-foreground"
      >
        {t("nav.skip")}
      </a>
      <Header />
      <main id="main" tabIndex={-1} className="flex-1 outline-none">
        <Outlet />
      </main>
      <Footer />
      <BottomNav />
      <Toaster
        position="top-center"
        theme={resolvedTheme === "dark" ? "dark" : "light"}
        offset={{ top: 80 }}
        mobileOffset={{ top: 80 }}
      />
    </div>
  );
}
