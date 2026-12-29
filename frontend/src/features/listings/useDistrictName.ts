import { useCallback } from "react";

import { isTranslationKey, useLanguage } from "@/i18n/useLanguage";

/** The API types a district as plain text; unknown ones are shown as they are. */
export function useDistrictName() {
  const { t } = useLanguage();
  return useCallback(
    (district: string) => {
      const key = `district.${district}`;
      return isTranslationKey(key) ? t(key) : district;
    },
    [t],
  );
}
