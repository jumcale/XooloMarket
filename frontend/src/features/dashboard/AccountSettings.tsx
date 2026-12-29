import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { Card } from "@/components/Page";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { useAuth, type CurrentUser } from "@/features/auth/authContext";
import { errorText } from "@/i18n/errors";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage } from "@/i18n/useLanguage";
import { isPhone, key, orNull, required } from "@/lib/validators";

const schema = z.object({
  full_name: required(120, 2),
  phone: z
    .string()
    .trim()
    .refine((v) => v === "" || isPhone(v), key("form.phone")),
  preferred_lang: z.enum(["so", "en"]),
});

function ProfileForm({ user }: { user: CurrentUser }) {
  const { t, setLang } = useLanguage();
  const { updateUser } = useAuth();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      full_name: user.full_name,
      phone: user.phone ?? "",
      preferred_lang: user.preferred_lang,
    },
  });
  const fieldError = useFieldError(errors);
  const save = useAction((body: Schemas["MeUpdate"]) => api.patch("/api/v1/me", { body }), {
    success: "common.saved",
    onSuccess: (me) => {
      updateUser(me);
      setLang(me.preferred_lang);
    },
  });
  const submit = handleSubmit((v) => {
    save.mutate({
      full_name: v.full_name,
      phone: orNull(v.phone),
      preferred_lang: v.preferred_lang,
    });
  });
  return (
    <form noValidate className="space-y-4" onSubmit={(event) => void submit(event)}>
      <Field id="me-name" label={t("dash.fullName")} error={fieldError("full_name")}>
        {(control) => <Input {...control} {...register("full_name")} autoComplete="name" />}
      </Field>
      <Field
        id="me-phone"
        label={`${t("dash.phonePrivate")} ${t("common.optional")}`}
        hint={t("dash.phoneHint")}
        error={fieldError("phone")}
      >
        {(control) => (
          <Input {...control} {...register("phone")} inputMode="tel" autoComplete="tel" />
        )}
      </Field>
      <Field id="me-lang" label={t("dash.language")}>
        {(control) => (
          <Select {...control} {...register("preferred_lang")}>
            <option value="so">Soomaali</option>
            <option value="en">English</option>
          </Select>
        )}
      </Field>
      <Button type="submit" disabled={save.isPending}>
        {t(save.isPending ? "common.saving" : "dash.saveProfile")}
      </Button>
    </form>
  );
}

function DeleteAccount({ onClose }: { onClose: () => void }) {
  const { t } = useLanguage();
  const { endSession } = useAuth();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  // Not useAction: refreshing this user's data afterwards would only fail.
  const remove = useMutation({
    mutationFn: () => api.delete("/api/v1/me", { body: { confirm: "DELETE" } }),
    onSuccess: async () => {
      toast.success(t("delete.done"));
      await navigate("/"); // leave the members-only page first, or it would ask them to sign in
      endSession();
    },
    onError: (error) => toast.error(errorText(t, error)),
  });
  return (
    <Modal
      open
      title={t("delete.title")}
      description={t("delete.body")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (text === "DELETE") remove.mutate();
        }}
      >
        <Field id="delete-confirm" label={t("delete.confirmLabel")}>
          {(control) => (
            <Input
              {...control}
              autoComplete="off"
              autoCapitalize="characters"
              value={text}
              onChange={(event) => {
                setText(event.target.value.trim());
              }}
            />
          )}
        </Field>
        <Button
          type="submit"
          variant="destructive"
          className="w-full"
          disabled={text !== "DELETE" || remove.isPending}
        >
          {t("delete.submit")}
        </Button>
      </form>
    </Modal>
  );
}

export function AccountSettings({ user }: { user: CurrentUser }) {
  const { t } = useLanguage();
  const { theme, setTheme } = useTheme();
  const [deleting, setDeleting] = useState(false);
  return (
    <Card className="space-y-6">
      <ProfileForm user={user} />
      <Field id="me-theme" label={t("theme.label")}>
        {(control) => (
          <Select
            {...control}
            value={theme ?? "system"}
            onChange={(event) => {
              setTheme(event.target.value);
            }}
          >
            {(["system", "light", "dark"] as const).map((value) => (
              <option key={value} value={value}>
                {t(`theme.${value}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <div className="border-t pt-4">
        <Button
          variant="outline"
          className="text-destructive"
          onClick={() => {
            setDeleting(true);
          }}
        >
          {t("delete.title")}
        </Button>
      </div>
      {deleting && (
        <DeleteAccount
          onClose={() => {
            setDeleting(false);
          }}
        />
      )}
    </Card>
  );
}
