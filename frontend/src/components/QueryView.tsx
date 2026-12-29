import type { UseQueryResult } from "@tanstack/react-query";
import { CloudOff } from "lucide-react";
import type { ReactNode } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ListSkeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";

interface QueryViewProps<T> {
  query: UseQueryResult<T, unknown>;
  skeleton?: ReactNode;
  children: (data: T) => ReactNode;
}

/** Skeleton while loading, an explained error with a retry, then the data. */
export function QueryView<T>({ query, skeleton, children }: QueryViewProps<T>) {
  const { t } = useLanguage();
  if (query.data !== undefined) return children(query.data);
  if (query.isPending) return skeleton ?? <ListSkeleton />;
  return (
    <EmptyState
      icon={CloudOff}
      heading="h2"
      title={errorText(t, query.error)}
      action={
        <Button variant="outline" onClick={() => void query.refetch()}>
          {t("common.retry")}
        </Button>
      }
    />
  );
}
