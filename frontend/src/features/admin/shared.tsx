import { SearchX } from "lucide-react";

import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import type { useAdminFilters } from "@/features/admin/useAdminFilters";
import { useLanguage } from "@/i18n/useLanguage";

type Filters = ReturnType<typeof useAdminFilters>;

export function AdminSearch({ filters }: { filters: Filters }) {
  const { t } = useLanguage();
  return (
    <form
      role="search"
      className="flex flex-1 items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        const q = new FormData(event.currentTarget).get("q");
        filters.set({ q: typeof q === "string" ? q.trim() : null });
      }}
    >
      <div className="min-w-0 flex-1">
        <Field id="admin-q" label={t("admin.search")}>
          {(control) => (
            <Input {...control} key={filters.q} type="search" name="q" defaultValue={filters.q} />
          )}
        </Field>
      </div>
      <Button type="submit" variant="outline">
        {t("home.search")}
      </Button>
    </form>
  );
}

export function AdminStatus(props: {
  filters: Filters;
  options: [value: string, label: string][];
}) {
  const { t } = useLanguage();
  const { filters, options } = props;
  return (
    <Field id="admin-status" label={t("admin.status")}>
      {(control) => (
        <Select
          {...control}
          value={filters.status ?? ""}
          onChange={(event) => {
            filters.set({ status: event.target.value });
          }}
        >
          <option value="">{t("common.any")}</option>
          {options.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}

export function AdminEmpty({ filters }: { filters: Filters }) {
  const { t } = useLanguage();
  return (
    <EmptyState
      icon={SearchX}
      heading="h2"
      title={t("admin.empty")}
      action={
        <Button
          variant="outline"
          onClick={() => {
            filters.set({ q: null, status: null });
          }}
        >
          {t("common.clear")}
        </Button>
      }
    />
  );
}
