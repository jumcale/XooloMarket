import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { PageLoading } from "@/components/PageLoading";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { AuthCard, FormError, PasswordInput } from "@/features/auth/AuthCard";
import { useAuth } from "@/features/auth/authContext";
import { registerSchema, type RegisterValues } from "@/features/auth/schemas";
import { useFieldError } from "@/i18n/useFieldError";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";
import { safeNext } from "@/routes/returnTo";

export function RegisterPage() {
  const { t, lang, setLang } = useLanguage();
  const { status, register: createAccount } = useAuth();
  const [params] = useSearchParams();
  const [failure, setFailure] = useState<unknown>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      password: "",
      preferred_lang: lang,
    },
  });
  const fieldError = useFieldError(errors);

  if (status === "loading") return <PageLoading />;
  if (status === "signed_in") return <Navigate to={safeNext(params.get("next"))} replace />;

  const submit = handleSubmit(async (values) => {
    setFailure(null);
    try {
      await createAccount(values);
      setLang(values.preferred_lang);
    } catch (error) {
      setFailure(error);
    }
  });

  return (
    <AuthCard
      title={t("auth.registerTitle")}
      description={t("auth.registerBody")}
      footer={
        <>
          {t("auth.haveAccount")}{" "}
          <Link
            to={{ pathname: "/login", search: params.toString() }}
            className="font-medium text-primary underline underline-offset-4"
          >
            {t("auth.signIn")}
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={(event) => void submit(event)} className="space-y-4">
        <Field id="full_name" label={t("auth.fullName")} error={fieldError("full_name")}>
          {(control) => <Input {...control} {...register("full_name")} autoComplete="name" />}
        </Field>
        <Field id="email" label={t("auth.email")} error={fieldError("email")}>
          {(control) => (
            <Input
              {...control}
              {...register("email")}
              type="email"
              autoComplete="username"
              autoCapitalize="none"
            />
          )}
        </Field>
        <Field
          id="password"
          label={t("auth.password")}
          hint={t("auth.passwordHint")}
          error={fieldError("password")}
        >
          {(control) => (
            <PasswordInput {...control} {...register("password")} autoComplete="new-password" />
          )}
        </Field>
        <Field id="preferred_lang" label={t("auth.language")}>
          {(control) => (
            <Select {...control} {...register("preferred_lang")}>
              <option value="so">{t("language.so")}</option>
              <option value="en">{t("language.en")}</option>
            </Select>
          )}
        </Field>
        <FormError message={failure ? errorText(t, failure) : null} />
        <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
          {t(isSubmitting ? "auth.creating" : "auth.register")}
        </Button>
      </form>
    </AuthCard>
  );
}
