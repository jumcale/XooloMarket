import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "@/api/client";
import type { ListingCardData } from "@/api/listings";
import { useAction } from "@/api/useAction";
import { ListingLine } from "@/components/ListingLine";
import { Pagination } from "@/components/Pagination";
import { QueryView } from "@/components/QueryView";
import { Checkbox, Field, Select } from "@/components/ui/field";
import { AdminEmpty, AdminSearch, AdminStatus } from "@/features/admin/shared";
import { useAdminFilters } from "@/features/admin/useAdminFilters";
import { useLanguage } from "@/i18n/useLanguage";
import { asOneOf } from "@/lib/marketplace";

const STATUSES: Schemas["ListingStatus"][] = [
  "draft",
  "pending_review",
  "published",
  "reserved",
  "sold",
  "expired",
  "suspended",
  "rejected",
];
const FLAGS = [
  ["veterinarian_verified", "check.vet"],
  ["inspection_completed", "check.inspection"],
  ["documents_uploaded", "check.documents"],
  ["featured", "admin.featured"],
] as const;

function Row({ listing }: { listing: ListingCardData }) {
  const { t } = useLanguage();
  const patch = useAction(
    (body: Schemas["AdminListingPatch"]) =>
      api.patch("/api/v1/admin/listings/{listing_id}", {
        path: { listing_id: listing.id },
        body,
      }),
    { success: "common.saved" },
  );
  return (
    <li className="space-y-3 rounded-2xl border bg-card p-4">
      <ListingLine listing={listing}>
        {listing.marketplace_id}, {listing.seller.full_name}
      </ListingLine>
      <div className="grid gap-x-4 sm:grid-cols-2">
        {FLAGS.map(([flag, label]) => (
          <Checkbox
            key={flag}
            label={t(label)}
            checked={listing[flag]}
            disabled={patch.isPending}
            onChange={(event) => {
              patch.mutate({ [flag]: event.target.checked });
            }}
          />
        ))}
      </div>
      <Field id={`status-${listing.id}`} label={t("admin.status")}>
        {(control) => (
          <Select
            {...control}
            value={listing.status}
            disabled={patch.isPending}
            onChange={(event) => {
              const status = asOneOf(STATUSES, event.target.value);
              if (status) patch.mutate({ status });
            }}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`listingStatus.${s}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </li>
  );
}

export function AdminListings() {
  const { t } = useLanguage();
  const filters = useAdminFilters();
  const query = {
    q: filters.q || null,
    status: asOneOf(STATUSES, filters.status) ?? null,
    page: filters.page,
    limit: 20,
  };
  const listings = useQuery({
    queryKey: ["admin", "listings", query],
    queryFn: ({ signal }) => api.get("/api/v1/admin/listings", { query, signal }),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_14rem]">
        <AdminSearch filters={filters} />
        <AdminStatus
          filters={filters}
          options={STATUSES.map((s) => [s, t(`listingStatus.${s}`)])}
        />
      </div>
      <QueryView query={listings}>
        {(page) =>
          page.items.length === 0 ? (
            <AdminEmpty filters={filters} />
          ) : (
            <>
              <ul className="grid gap-3 lg:grid-cols-2">
                {page.items.map((listing) => (
                  <Row key={listing.id} listing={listing} />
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
