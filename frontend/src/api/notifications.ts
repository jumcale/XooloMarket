import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/api/client";

const KEY = ["notifications"] as const;

export function useNotifications(enabled: boolean) {
  return useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) => api.get("/api/v1/me/notifications", { signal }),
    enabled,
    refetchInterval: 60_000,
  });
}

export function useMarkNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["NotificationsReadIn"]) =>
      api.post("/api/v1/me/notifications/read", { body }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}
