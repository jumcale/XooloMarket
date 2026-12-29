import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useBlocker, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { api, ApiError, type Schemas } from "@/api/client";
import { useListing, type ListingDetailData } from "@/api/listings";
import { useAction } from "@/api/useAction";
import { ConfirmModal } from "@/components/ConfirmModal";
import { NotFoundPage } from "@/components/NotFoundPage";
import { Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/authContext";
import { PhotoStep } from "@/features/sell/PhotoStep";
import {
  newValues,
  sellSchema,
  stepOf,
  STEPS,
  toCreate,
  toUpdate,
  valuesOf,
  type SellValues,
} from "@/features/sell/sellSchema";
import {
  HealthStep,
  InfoStep,
  LocationStep,
  PreviewStep,
  PriceStep,
  TypeStep,
} from "@/features/sell/steps";
import { usePhotos } from "@/features/sell/usePhotos";
import { useLanguage } from "@/i18n/useLanguage";

const LAST = STEPS.length - 1;

interface WizardProps {
  existing?: { listing: ListingDetailData; contact: Schemas["ContactOut"] };
}

function Wizard({ existing }: WizardProps) {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const user = useCurrentUser();
  const [params, setParams] = useSearchParams();
  const editing = existing !== undefined;
  // The step is in the URL, so the phone's Back button goes back one step and keeps the form.
  const [reached, setReached] = useState(editing ? LAST : 0);
  const wanted = Number(params.get("step") ?? 1) - 1;
  const step = Number.isInteger(wanted) ? Math.min(Math.max(wanted, 0), reached) : 0;
  const current = STEPS[step] ?? { name: "type" as const, fields: [] };

  const form = useForm<SellValues>({
    resolver: zodResolver(sellSchema),
    defaultValues: existing
      ? valuesOf(existing.listing, existing.contact)
      : newValues(user?.phone ?? null),
  });
  const photos = usePhotos(
    existing?.listing.photos.map((p) => ({
      id: p.storage_key,
      url: p.thumb_url,
      key: p.storage_key,
      percent: 100,
    })) ?? [],
  );

  const saved = useRef(false);
  const savedKeys = existing?.listing.photos.map((p) => p.storage_key).join() ?? "";
  const changed = form.formState.isDirty || photos.uploading || photos.keys.join() !== savedKeys;
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      changed && !saved.current && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (!changed) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
    };
  }, [changed]);

  const heading = useRef<HTMLHeadingElement>(null);
  const shown = useRef(step);
  useEffect(() => {
    if (shown.current === step) return;
    shown.current = step;
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [step]);

  const goTo = (index: number) => {
    setReached((r) => Math.max(r, index));
    setParams({ step: String(index + 1) });
  };
  const next = async () => {
    if (current.name === "photos" && photos.uploading) {
      toast.error(t("sell.waitUploads"));
      return;
    }
    if (await form.trigger(current.fields, { shouldFocus: true })) goTo(step + 1);
  };

  const save = useAction(
    ({ values, publish }: { values: SellValues; publish: boolean }) =>
      existing
        ? api.patch("/api/v1/listings/{listing_id}", {
            path: { listing_id: existing.listing.id },
            body: toUpdate(values, photos.keys),
          })
        : api.post("/api/v1/listings", {
            body: toCreate(values, photos.keys, publish),
          }),
    {
      success: (_, { publish }) =>
        editing ? "common.saved" : publish ? "sell.published" : "sell.draftSaved",
      onSuccess: () => {
        saved.current = true;
        void navigate("/dashboard");
      },
    },
  );
  const submit = (publish: boolean) => {
    if (photos.uploading) {
      toast.error(t("sell.waitUploads"));
      return;
    }
    void form.handleSubmit(
      (values) => {
        save.mutate({ values, publish });
      },
      (errors) => {
        toast.error(t("sell.fixErrors"));
        goTo(stepOf(Object.keys(errors)));
      },
    )();
  };

  const stepProps = { form, editing };
  return (
    <Page title={t(editing ? "sell.editTitle" : "sell.newTitle")} narrow>
      <p className="text-sm text-muted-foreground">
        {t("common.step", { step: step + 1, total: STEPS.length })}
      </p>
      <div aria-hidden className="mt-2 flex gap-1">
        {STEPS.map(({ name }, i) => (
          <span
            key={name}
            className={`h-1.5 flex-1 rounded-full ${i <= step ? "bg-primary" : "bg-muted"}`}
          />
        ))}
      </div>
      <form
        noValidate
        className="mt-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (step < LAST) void next();
        }}
      >
        <h2 ref={heading} tabIndex={-1} className="mb-4 text-lg font-semibold outline-none">
          {t(`sell.step.${current.name}`)}
        </h2>
        {current.name === "type" && <TypeStep {...stepProps} />}
        {current.name === "photos" && <PhotoStep photos={photos} />}
        {current.name === "info" && <InfoStep {...stepProps} />}
        {current.name === "location" && <LocationStep {...stepProps} />}
        {current.name === "price" && <PriceStep {...stepProps} />}
        {current.name === "health" && <HealthStep {...stepProps} />}
        {current.name === "preview" && (
          <>
            {/* Above the Back/Next row, so a double tap on Next can't land on Publish. */}
            <div className="mb-5 grid gap-2 sm:grid-cols-2">
              <Button
                type="button"
                size="lg"
                disabled={save.isPending}
                onClick={() => {
                  submit(true);
                }}
              >
                {editing
                  ? t(save.isPending ? "common.saving" : "sell.saveChanges")
                  : t(save.isPending ? "sell.publishing" : "sell.publish")}
              </Button>
              {!editing && (
                <Button
                  type="button"
                  size="lg"
                  variant="outline"
                  disabled={save.isPending}
                  onClick={() => {
                    submit(false);
                  }}
                >
                  {t("sell.saveDraft")}
                </Button>
              )}
            </div>
            <PreviewStep form={form} photos={photos} />
          </>
        )}
        <div className="mt-6 flex justify-between gap-3">
          {step > 0 ? (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                goTo(step - 1);
              }}
            >
              {t("common.back")}
            </Button>
          ) : (
            <span />
          )}
          {step < LAST && <Button type="submit">{t("common.next")}</Button>}
        </div>
      </form>
      {blocker.state === "blocked" && (
        <ConfirmModal
          open
          title={t("sell.leave.title")}
          body={t("sell.leave")}
          confirmLabel={t("sell.leave.confirm")}
          destructive
          onClose={() => {
            blocker.reset();
          }}
          onConfirm={() => {
            blocker.proceed();
          }}
        />
      )}
    </Page>
  );
}

export function SellPage() {
  return <Wizard />;
}

export function EditListingPage() {
  const { id = "" } = useParams();
  const { t } = useLanguage();
  const listing = useListing(id);
  const contact = useQuery({
    queryKey: ["contact", id],
    queryFn: ({ signal }) =>
      api.get("/api/v1/listings/{listing_id}/contact", {
        path: { listing_id: id },
        signal,
      }),
    enabled: listing.data?.is_owner === true,
    gcTime: 0,
  });
  if (listing.error instanceof ApiError && [404, 422].includes(listing.error.status)) {
    return <NotFoundPage />;
  }
  return (
    <QueryView query={listing}>
      {(data) => {
        if (!data.is_owner) return <NotFoundPage />;
        if (["sold", "suspended", "rejected"].includes(data.status)) {
          return (
            <Page title={t("sell.editTitle")} narrow>
              <p>{t("sell.notEditable")}</p>
            </Page>
          );
        }
        return (
          <QueryView query={contact}>
            {(c) => <Wizard key={data.id} existing={{ listing: data, contact: c }} />}
          </QueryView>
        );
      }}
    </QueryView>
  );
}
