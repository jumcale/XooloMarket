import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "@/api/client";
import type { Transporter } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { QueryView } from "@/components/QueryView";
import { Checkbox } from "@/components/ui/field";
import { AdminEmpty } from "@/features/admin/shared";
import { useAdminFilters } from "@/features/admin/useAdminFilters";
import { TransporterCard } from "@/features/transport/TransportPage";
import { useLanguage } from "@/i18n/useLanguage";

function Row({ transporter }: { transporter: Transporter }) {
  const { t } = useLanguage();
  const patch = useAction(
    (body: Schemas["AdminTransporterPatch"]) =>
      api.patch("/api/v1/admin/transporters/{profile_id}", {
        path: { profile_id: transporter.id },
        body,
      }),
    { success: "common.saved" },
  );
  return (
    <li className="space-y-1">
      <TransporterCard transporter={transporter} />
      <div className="px-4">
        <Checkbox
          label={t("transport.checked")}
          checked={transporter.verified}
          disabled={patch.isPending}
          onChange={(event) => {
            patch.mutate({ verified: event.target.checked });
          }}
        />
        <Checkbox
          label={t("admin.isActive")}
          checked={transporter.active}
          disabled={patch.isPending}
          onChange={(event) => {
            patch.mutate({ active: event.target.checked });
          }}
        />
      </div>
    </li>
  );
}

export function AdminTransporters() {
  const filters = useAdminFilters();
  const transporters = useQuery({
    queryKey: ["admin", "transporters"],
    queryFn: ({ signal }) => api.get("/api/v1/admin/transporters", { signal }),
  });
  return (
    <QueryView query={transporters}>
      {(list) =>
        list.length === 0 ? (
          <AdminEmpty filters={filters} />
        ) : (
          <ul className="grid items-start gap-4 lg:grid-cols-2">
            {list.map((transporter) => (
              <Row key={transporter.id} transporter={transporter} />
            ))}
          </ul>
        )
      }
    </QueryView>
  );
}
