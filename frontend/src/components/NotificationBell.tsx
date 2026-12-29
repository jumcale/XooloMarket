import { Bell } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { useMarkNotificationsRead, useNotifications } from "@/api/notifications";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { errorText } from "@/i18n/errors";
import { notificationText } from "@/i18n/notifications";
import { useLanguage } from "@/i18n/useLanguage";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Render only for signed-in users. */
export function NotificationBell() {
  const { t, lang } = useLanguage();
  const navigate = useNavigate();
  const { data, error } = useNotifications(true);
  const markRead = useMarkNotificationsRead();
  const unread = data?.unread_count ?? 0;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={
            unread > 0 ? t("notifications.unread", { count: unread }) : t("notifications.title")
          }
        >
          <Bell aria-hidden />
          {unread > 0 && (
            <span
              aria-hidden
              className="absolute top-1 right-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-destructive px-1 text-xs font-semibold text-destructive-foreground"
            >
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[min(22rem,calc(100vw-1.5rem))]">
        <DropdownMenuLabel>{t("notifications.title")}</DropdownMenuLabel>
        {error && !data && (
          <p className="px-3 py-4 text-sm text-destructive">{errorText(t, error)}</p>
        )}
        {data?.items.length === 0 && (
          <p className="px-3 py-4 text-sm text-muted-foreground">{t("notifications.empty")}</p>
        )}
        {data?.items.map((item) => (
          <DropdownMenuItem
            key={item.id}
            className="items-start"
            onSelect={() => {
              if (!item.read_at) markRead.mutate({ ids: [item.id], all: false });
              if (item.link) void navigate(item.link);
            }}
          >
            <span
              aria-hidden
              className={cn(
                "mt-1.5 size-2 shrink-0 rounded-full",
                item.read_at ? "bg-transparent" : "bg-primary",
              )}
            />
            <span className="min-w-0">
              {!item.read_at && <span className="sr-only">{t("notifications.new")}: </span>}
              <span className={cn("block break-words", !item.read_at && "font-medium")}>
                {notificationText(t, item)}
              </span>
              <time dateTime={item.created_at} className="block text-xs text-muted-foreground">
                {formatDateTime(item.created_at, lang)}
              </time>
            </span>
          </DropdownMenuItem>
        ))}
        {unread > 0 && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              className="justify-center font-medium text-primary"
              onSelect={(event) => {
                event.preventDefault(); // keep the list open to show the result
                markRead.mutate({ all: true });
              }}
            >
              {t("notifications.markAll")}
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
