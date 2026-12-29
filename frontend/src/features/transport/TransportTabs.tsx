import { useLocation } from "react-router-dom";

import { useMyTransporterProfile } from "@/api/trade";
import { Tabs } from "@/components/Tabs";
import { useCurrentUser } from "@/features/auth/authContext";
import { useLanguage } from "@/i18n/useLanguage";

export function TransportTabs() {
  const { t } = useLanguage();
  const { pathname } = useLocation();
  const { data: profile } = useMyTransporterProfile(useCurrentUser() !== null);
  const tab = (to: string, label: string) => ({
    to,
    label,
    active: pathname === to,
  });
  return (
    <Tabs
      label={t("nav.transport")}
      items={[
        tab("/transport", t("transport.find")),
        tab("/transport/requests", t("transport.requests")),
        tab("/transport/profile", t(profile ? "transport.myProfile" : "transport.profile")),
      ]}
    />
  );
}
