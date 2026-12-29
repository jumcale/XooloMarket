import { useLanguage } from "@/i18n/useLanguage";
import { formatDateTime } from "@/lib/format";

export interface TimelineItem {
  label: string;
  detail?: string | null | undefined;
  at: string;
}

/** What happened and when, oldest first. Folded away so a list of cards stays short. */
export function Timeline({ items }: { items: TimelineItem[] }) {
  const { t, lang } = useLanguage();
  const sorted = [...items].sort((a, b) => a.at.localeCompare(b.at));
  return (
    <details>
      <summary className="flex min-h-11 w-fit cursor-pointer items-center text-sm font-medium text-primary underline underline-offset-4">
        {t("offers.history")}
      </summary>
      <ol className="mt-1 space-y-3 border-l-2 pl-4">
        {sorted.map((item, i) => (
          <li key={i} className="text-sm">
            <p className="font-medium">{item.label}</p>
            {item.detail && <p className="break-words">{item.detail}</p>}
            <time dateTime={item.at} className="text-xs text-muted-foreground">
              {formatDateTime(item.at, lang)}
            </time>
          </li>
        ))}
      </ol>
    </details>
  );
}
