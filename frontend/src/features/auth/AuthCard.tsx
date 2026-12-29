import { Eye, EyeOff } from "lucide-react";
import { forwardRef, useState, type ComponentPropsWithoutRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { useLanguage } from "@/i18n/useLanguage";

interface AuthCardProps {
  title: string;
  description: string;
  footer: ReactNode;
  children: ReactNode;
}

export function AuthCard({ title, description, footer, children }: AuthCardProps) {
  return (
    <div className="mx-auto max-w-md px-4 py-8 sm:py-14">
      <h1 className="text-2xl font-semibold text-balance">{title}</h1>
      <p className="mt-2 text-pretty text-muted-foreground">{description}</p>
      <div className="mt-6 rounded-2xl border bg-card p-5">{children}</div>
      <p className="mt-5 text-center text-sm text-muted-foreground">{footer}</p>
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  // Always in the DOM, so screen readers announce the text when it appears.
  return (
    <div role="alert">
      {message && (
        <p className="rounded-xl border border-destructive px-3 py-2.5 text-sm text-destructive">
          {message}
        </p>
      )}
    </div>
  );
}

export const PasswordInput = forwardRef<
  HTMLInputElement,
  ComponentPropsWithoutRef<"input">
>(function PasswordInput(props, ref) {
  const { t } = useLanguage();
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <Input ref={ref} {...props} type={visible ? "text" : "password"} className="pr-12" />
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="absolute inset-y-0 right-0"
        aria-label={t(visible ? "auth.hidePassword" : "auth.showPassword")}
        onClick={() => {
          setVisible(!visible);
        }}
      >
        {visible ? <EyeOff aria-hidden /> : <Eye aria-hidden />}
      </Button>
    </div>
  );
});
