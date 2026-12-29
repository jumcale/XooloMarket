import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

interface PaginationProps {
  page: number;
  limit: number;
  total: number;
  onPage: (page: number) => void;
}

export function Pagination({ page, limit, total, onPage }: PaginationProps) {
  const { t } = useLanguage();
  const pages = Math.max(1, Math.ceil(total / limit));
  if (pages === 1) return null;
  return (
    <div className="mt-6 flex items-center justify-center gap-3">
      <Button
        variant="outline"
        size="icon"
        disabled={page <= 1}
        aria-label={t("common.previous")}
        onClick={() => {
          onPage(page - 1);
        }}
      >
        <ChevronLeft aria-hidden />
      </Button>
      <span className="text-sm tabular-nums">{t("common.pageOf", { page, pages })}</span>
      <Button
        variant="outline"
        size="icon"
        disabled={page >= pages}
        aria-label={t("common.next")}
        onClick={() => {
          onPage(page + 1);
        }}
      >
        <ChevronRight aria-hidden />
      </Button>
    </div>
  );
}
