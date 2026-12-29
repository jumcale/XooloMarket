import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { PageLoading } from "@/components/PageLoading";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { AuthCard, FormError, PasswordInput } from "@/features/auth/AuthCard";
import { useAuth } from "@/features/auth/authContext";
import { loginSchema, type LoginValues } from "@/features/auth/schemas";
import { useFieldError } from "@/features/auth/useFieldError";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";
import { safeNext } from "@/routes/returnTo";

export function LoginPage() {
  const { t } = useLanguage();
  const { status, signIn } = useAuth();
  const [params] = useSearchParams();
  const [failure, setFailure] = useState<unknown>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });
  const fieldError = useFieldError(errors);

  if (status === "loading") return <PageLoading />;
  // Covers both "already signed in" and the moment signIn succeeds.
  if (status === "signed_in") return <Navigate to={safeNext(params.get("next"))} replace />;

  const submit = handleSubmit(async (values) => {
    setFailure(null);
    try {
      await signIn(values);
    } catch (error) {
      setFailure(error);
    }
  });

  return (
    <AuthCard
      title={t("auth.loginTitle")}
      description={t("auth.loginBody")}
      footer={
        <>
          {t("auth.noAccount")}{" "}
          <Link
            to={{ pathname: "/register", search: params.toString() }}
            className="font-medium text-primary underline underline-offset-4"
          >
            {t("auth.register")}
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={(event) => void submit(event)} className="space-y-4">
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
        <Field id="password" label={t("auth.password")} error={fieldError("password")}>
          {(control) => (
            <PasswordInput
              {...control}
              {...register("password")}
              autoComplete="current-password"
            />
          )}
        </Field>
        <FormError message={failure ? errorText(t, failure) : null} />
        <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
          {t(isSubmitting ? "auth.signingIn" : "auth.signIn")}
        </Button>
      </form>
    </AuthCard>
  );
}
