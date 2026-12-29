import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { errorText } from "@/i18n/errors";
import { useLanguage, type TranslationKey } from "@/i18n/useLanguage";

interface ActionOptions<R, V> {
  /** Toast shown when it worked. */
  success?: TranslationKey | ((result: R, variables: V) => TranslationKey);
  onSuccess?: (result: R, variables: V) => void;
  /** Return true when the error was handled on the page, to skip the toast. */
  onError?: (error: unknown) => boolean;
}

/**
 * Every mutation goes through here: a bilingual toast for success and failure, and fresh data
 * afterwards. All queries are marked stale, because one action often moves several things at once
 * (an accepted offer changes offers, orders, the listing and the inbox). Only what's on screen is
 * fetched again. It also refreshes after a failure, since a 409 means the screen was out of date.
 */
export function useAction<V = void, R = unknown>(
  mutationFn: (variables: V) => Promise<R>,
  { success, onSuccess, onError }: ActionOptions<R, V> = {},
) {
  const queryClient = useQueryClient();
  const { t } = useLanguage();
  return useMutation<R, unknown, V>({
    mutationFn,
    onSuccess: (result, variables) => {
      if (success)
        toast.success(t(typeof success === "function" ? success(result, variables) : success));
      onSuccess?.(result, variables);
    },
    onError: (error) => {
      if (!onError?.(error)) toast.error(errorText(t, error));
    },
    onSettled: () => {
      void queryClient.invalidateQueries();
    },
  });
}
