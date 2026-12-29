import { useQuery } from "@tanstack/react-query";
import { ClipboardList, Plus, SearchX } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { EmptyState } from "@/components/EmptyState";
import { Modal } from "@/components/Modal";
import { Card, Facts, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { StatusBadge } from "@/components/StatusBadge";
import { Tabs } from "@/components/Tabs";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/authContext";
import { ListingCard } from "@/features/listings/ListingCard";
import { ProcurementForm } from "@/features/procurement/ProcurementForm";
import { useLanguage } from "@/i18n/useLanguage";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import { SPECIES_EMOJI } from "@/lib/marketplace";
import { useRequireAuthAction } from "@/routes/useRequireAuthAction";

type Request = Schemas["ProcurementOut"];

function Matches({ request, onClose }: { request: Request; onClose: () => void }) {
  const { t } = useLanguage();
  const matches = useQuery({
    queryKey: ["procurement", "matches", request.id],
    queryFn: ({ signal }) =>
      api.get("/api/v1/procurement/{request_id}/matches", {
        path: { request_id: request.id },
        signal,
      }),
  });
  return (
    <Modal
      open
      title={t("procurement.matchesTitle")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <QueryView query={matches}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={SearchX}
              heading="h2"
              title={t("procurement.noMatches")}
              action={
                <Button variant="outline" onClick={onClose}>
                  {t("common.close")}
                </Button>
              }
            />
          ) : (
            <ul className="space-y-4">
              {list.map(({ listing, coverage }) => (
                <li key={listing.id}>
                  <p className="mb-1.5 text-sm font-medium">
                    {t("procurement.coverage", {
                      percent: Math.round(Number(coverage) * 100),
                    })}
                  </p>
                  <ListingCard listing={listing} />
                </li>
              ))}
            </ul>
          )
        }
      </QueryView>
    </Modal>
  );
}

function RequestCard({ request }: { request: Request }) {
  const { t, lang } = useLanguage();
  const [showMatches, setShowMatches] = useState(false);
  const close = useAction(
    () =>
      api.patch("/api/v1/procurement/{request_id}", {
        path: { request_id: request.id },
        body: { status: "closed" },
      }),
    { success: "procurement.closed" },
  );
  const range = (low: string | null, high: string | null) =>
    low || high
      ? [low, high].map((v) => (v ? formatNumber(v, lang) : "…")).join(" – ")
      : t("common.any");
  const facts: [string, string][] = [
    [t("listing.sex"), request.sex ? t(`sex.${request.sex}`) : t("common.any")],
    [t("procurement.ageRange"), range(request.age_min_years, request.age_max_years)],
    [t("procurement.weightRange"), range(request.weight_min_kg, request.weight_max_kg)],
    [
      t("procurement.origin"),
      request.origin_region ? t(`region.${request.origin_region}`) : t("common.any"),
    ],
  ];
  if (request.required_date)
    facts.push([t("procurement.date"), formatDate(request.required_date, lang)]);
  if (request.budget)
    facts.push([t("procurement.budget"), formatMoney(request.budget, request.currency, lang)]);
  return (
    <Card className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold">
            <span aria-hidden>{SPECIES_EMOJI[request.species]} </span>
            {t("procurement.wants", {
              count: formatNumber(request.quantity, lang),
              species: t(`species.${request.species}`),
            })}
          </h2>
          <p className="text-sm break-words text-muted-foreground">
            {request.company_name}, {request.contact_name}
          </p>
        </div>
        <StatusBadge status={request.status} label={t(`procurementStatus.${request.status}`)} />
      </div>
      <Facts items={facts} />
      {request.health_requirements && (
        <p className="break-words">
          <span className="font-medium">{t("procurement.health")}: </span>
          {request.health_requirements}
        </p>
      )}
      {request.documentation_requirements && (
        <p className="break-words">
          <span className="font-medium">{t("procurement.docs")}: </span>
          {request.documentation_requirements}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() => {
            setShowMatches(true);
          }}
        >
          {t("procurement.matches")}
        </Button>
        {request.is_owner && request.status !== "closed" && (
          <Button
            variant="ghost"
            disabled={close.isPending}
            onClick={() => {
              close.mutate();
            }}
          >
            {t("procurement.close")}
          </Button>
        )}
      </div>
      {showMatches && (
        <Matches
          request={request}
          onClose={() => {
            setShowMatches(false);
          }}
        />
      )}
    </Card>
  );
}

export function ProcurementPage() {
  const { t } = useLanguage();
  const user = useCurrentUser();
  const requireAuth = useRequireAuthAction();
  const [params] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const mine = user !== null && params.get("tab") === "mine";
  const requests = useQuery({
    queryKey: ["procurement", mine ? "mine" : "all", user?.id ?? null],
    queryFn: ({ signal }) => api.get("/api/v1/procurement", { query: { mine }, signal }),
  });
  const create = requireAuth(() => {
    setCreating(true);
  });
  return (
    <Page
      title={t("procurement.title")}
      description={t("procurement.body")}
      narrow
      action={
        <Button onClick={create}>
          <Plus aria-hidden />
          {t("procurement.new")}
        </Button>
      }
    >
      {user && (
        <Tabs
          label={t("procurement.title")}
          items={[
            { to: "/procurement", label: t("procurement.all"), active: !mine },
            {
              to: "/procurement?tab=mine",
              label: t("procurement.mine"),
              active: mine,
            },
          ]}
        />
      )}
      <QueryView query={requests}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={ClipboardList}
              heading="h2"
              title={t("procurement.empty.title")}
              description={t("procurement.empty.body")}
              action={<Button onClick={create}>{t("procurement.new")}</Button>}
            />
          ) : (
            <div className="space-y-4">
              {list.map((request) => (
                <RequestCard key={request.id} request={request} />
              ))}
            </div>
          )
        }
      </QueryView>
      {creating && (
        <ProcurementForm
          onClose={() => {
            setCreating(false);
          }}
        />
      )}
    </Page>
  );
}
