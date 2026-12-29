import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { ConfirmModal } from "@/components/ConfirmModal";
import { QueryView } from "@/components/QueryView";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { AdminEmpty, AdminStatus } from "@/features/admin/shared";
import { useAdminFilters } from "@/features/admin/useAdminFilters";
import { isTranslationKey, useLanguage } from "@/i18n/useLanguage";
import { formatDateTime } from "@/lib/format";
import { asOneOf } from "@/lib/marketplace";

type Status = Schemas["ReportStatus"];
const STATUSES: Status[] = ["open", "reviewing", "resolved", "dismissed"];

function Row({ report }: { report: Schemas["ReportOut"] }) {
  const { t, lang } = useLanguage();
  const [next, setNext] = useState<Status | null>(null);
  const patch = useAction(
    (body: Schemas["AdminReportPatch"]) =>
      api.patch("/api/v1/admin/reports/{report_id}", {
        path: { report_id: report.id },
        body,
      }),
    {
      success: "common.saved",
      onSuccess: () => {
        setNext(null);
      },
    },
  );
  const reason = `report.reason.${report.reason}`;
  return (
    <li className="space-y-3 rounded-2xl border bg-card p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-semibold">{isTranslationKey(reason) ? t(reason) : report.reason}</p>
          <time dateTime={report.created_at} className="text-xs text-muted-foreground">
            {formatDateTime(report.created_at, lang)}
          </time>
        </div>
        <StatusBadge status={report.status} label={t(`reportStatus.${report.status}`)} />
      </div>
      <p className="text-sm">
        {t("admin.reportTarget")}:{" "}
        {report.target_type === "listing" ? (
          <Link
            to={`/listing/${report.target_id}`}
            className="font-medium text-primary underline underline-offset-4"
          >
            {t("admin.target.listing")}
          </Link>
        ) : (
          <span className="selectable break-all">
            {t("admin.target.user")} {report.target_id}
          </span>
        )}
      </p>
      {report.details && <p className="selectable break-words">{report.details}</p>}
      {report.admin_note && (
        <p className="rounded-xl bg-muted px-3 py-2 text-sm break-words">
          {t("admin.adminNote")}: {report.admin_note}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {STATUSES.filter((s) => s !== report.status && s !== "open").map((s) => (
          <Button
            key={s}
            size="sm"
            variant="outline"
            onClick={() => {
              setNext(s);
            }}
          >
            {t(`reportStatus.${s}`)}
          </Button>
        ))}
      </div>
      {next && (
        <ConfirmModal
          open
          title={t(`reportStatus.${next}`)}
          body={report.details ?? ""}
          confirmLabel={t("common.save")}
          note={{ label: `${t("admin.adminNote")} ${t("common.optional")}` }}
          busy={patch.isPending}
          onClose={() => {
            setNext(null);
          }}
          onConfirm={(note) => {
            // An empty note keeps the one already there.
            patch.mutate({
              status: next,
              ...(note ? { admin_note: note } : {}),
            });
          }}
        />
      )}
    </li>
  );
}

export function AdminReports() {
  const { t } = useLanguage();
  const filters = useAdminFilters();
  const query = { status: asOneOf(STATUSES, filters.status) ?? null };
  const reports = useQuery({
    queryKey: ["admin", "reports", query],
    queryFn: ({ signal }) => api.get("/api/v1/admin/reports", { query, signal }),
  });
  return (
    <>
      <div className="mb-4 max-w-xs">
        <AdminStatus filters={filters} options={STATUSES.map((s) => [s, t(`reportStatus.${s}`)])} />
      </div>
      <QueryView query={reports}>
        {(list) =>
          list.length === 0 ? (
            <AdminEmpty filters={filters} />
          ) : (
            <ul className="grid items-start gap-3 lg:grid-cols-2">
              {list.map((report) => (
                <Row key={report.id} report={report} />
              ))}
            </ul>
          )
        }
      </QueryView>
    </>
  );
}
