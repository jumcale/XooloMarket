import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { ConfirmModal } from "@/components/ConfirmModal";
import { Pagination } from "@/components/Pagination";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/field";
import { AdminEmpty, AdminSearch } from "@/features/admin/shared";
import { useAdminFilters } from "@/features/admin/useAdminFilters";
import { useCurrentUser } from "@/features/auth/authContext";
import { useLanguage } from "@/i18n/useLanguage";
import { formatDate } from "@/lib/format";

const FLAGS = [
  ["phone_verified", "check.phone"],
  ["identity_verified", "check.identity"],
  ["business_verified", "check.business"],
] as const;

function Row({ user }: { user: Schemas["AdminUserOut"] }) {
  const { t, lang } = useLanguage();
  const me = useCurrentUser();
  const [confirming, setConfirming] = useState(false);
  const patch = useAction(
    (body: Schemas["AdminUserPatch"]) =>
      api.patch("/api/v1/admin/users/{user_id}", {
        path: { user_id: user.id },
        body,
      }),
    {
      success: "common.saved",
      onSuccess: () => {
        setConfirming(false);
      },
    },
  );
  const deleted = user.deleted_at !== null;
  return (
    <li className="rounded-2xl border bg-card p-4">
      <p className="font-semibold break-words">{user.full_name}</p>
      <p className="text-sm break-words text-muted-foreground">
        {user.email}
        {user.role === "admin" && `, ${t("role.admin")}`}
        {`, ${formatDate(user.created_at, lang)}`}
      </p>
      <div className="my-2">
        {FLAGS.map(([flag, label]) => (
          <Checkbox
            key={flag}
            label={t(label)}
            checked={user[flag]}
            disabled={patch.isPending || deleted}
            onChange={(event) => {
              patch.mutate({ [flag]: event.target.checked });
            }}
          />
        ))}
      </div>
      {!deleted && user.id !== me?.id && (
        <Button
          variant="outline"
          disabled={patch.isPending}
          onClick={() => {
            if (user.is_active) setConfirming(true);
            else patch.mutate({ is_active: true });
          }}
        >
          {t(user.is_active ? "admin.deactivate" : "admin.activate")}
        </Button>
      )}
      {confirming && (
        <ConfirmModal
          open
          destructive
          title={t("admin.deactivate")}
          body={`${user.full_name}. ${t("admin.deactivateWarning")}`}
          confirmLabel={t("admin.deactivate")}
          busy={patch.isPending}
          onClose={() => {
            setConfirming(false);
          }}
          onConfirm={() => {
            patch.mutate({ is_active: false });
          }}
        />
      )}
    </li>
  );
}

export function AdminUsers() {
  const filters = useAdminFilters();
  const query = { q: filters.q || null, page: filters.page, limit: 20 };
  const users = useQuery({
    queryKey: ["admin", "users", query],
    queryFn: ({ signal }) => api.get("/api/v1/admin/users", { query, signal }),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <div className="mb-4 max-w-xl">
        <AdminSearch filters={filters} />
      </div>
      <QueryView query={users}>
        {(page) =>
          page.items.length === 0 ? (
            <AdminEmpty filters={filters} />
          ) : (
            <>
              <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {page.items.map((user) => (
                  <Row key={user.id} user={user} />
                ))}
              </ul>
              <Pagination
                page={page.page}
                limit={page.limit}
                total={page.total}
                onPage={(n) => {
                  filters.set({ page: String(n) });
                }}
              />
            </>
          )
        }
      </QueryView>
    </>
  );
}
