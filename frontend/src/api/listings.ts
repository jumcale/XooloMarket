import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, type Options, type Schemas } from "@/api/client";
import { useCurrentUser } from "@/features/auth/authContext";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";

export type ListingCardData = Schemas["ListingCard"];
export type ListingDetailData = Schemas["ListingDetail"];
export type BrowseQuery = NonNullable<Options<"/api/v1/listings", "get">["query"]>;

export function useBrowse(query: BrowseQuery) {
  return useQuery({
    queryKey: ["listings", "browse", query],
    queryFn: ({ signal }) => api.get("/api/v1/listings", { query, signal }),
    placeholderData: keepPreviousData,
  });
}

export function useFeatured() {
  return useQuery({
    queryKey: ["listings", "featured"],
    queryFn: ({ signal }) => api.get("/api/v1/listings/featured", { signal }),
  });
}

export function useListing(id: string) {
  const user = useCurrentUser(); // owners see drafts and their own actions
  return useQuery({
    queryKey: ["listings", "detail", id, user?.id ?? null],
    queryFn: ({ signal }) =>
      api.get("/api/v1/listings/{listing_id}", {
        path: { listing_id: id },
        signal,
      }),
  });
}

export function useMyListings() {
  return useQuery({
    queryKey: ["listings", "mine"],
    queryFn: ({ signal }) => api.get("/api/v1/me/listings", { signal }),
  });
}

const FAVORITES = ["listings", "favorites"] as const;

export function useFavorites() {
  const user = useCurrentUser();
  return useQuery({
    queryKey: FAVORITES,
    queryFn: ({ signal }) => api.get("/api/v1/me/favorites", { signal }),
    enabled: user !== null,
  });
}

/** The one optimistic update in the app (SPEC §8): the heart changes at once, and changes back if
 *  the server refuses. */
export function useToggleFavorite(listing: ListingCardData) {
  const queryClient = useQueryClient();
  const { t } = useLanguage();
  const { data: favorites } = useFavorites();
  const isFavorite = favorites?.some((f) => f.id === listing.id) ?? false;

  const mutation = useMutation({
    mutationFn: async (add: boolean) => {
      const path = { listing_id: listing.id };
      if (add) await api.put("/api/v1/listings/{listing_id}/favorite", { path });
      else await api.delete("/api/v1/listings/{listing_id}/favorite", { path });
    },
    onMutate: async (add) => {
      await queryClient.cancelQueries({ queryKey: FAVORITES });
      const before = queryClient.getQueryData<ListingCardData[]>(FAVORITES);
      queryClient.setQueryData<ListingCardData[]>(FAVORITES, (list = []) =>
        add ? [listing, ...list] : list.filter((f) => f.id !== listing.id),
      );
      return { before };
    },
    onSuccess: (_, add) => toast.success(t(add ? "listing.favorited" : "listing.unfavorited")),
    onError: (error, _, context) => {
      queryClient.setQueryData(FAVORITES, context?.before);
      toast.error(errorText(t, error));
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: FAVORITES }),
  });

  return {
    isFavorite,
    toggle: () => {
      if (!mutation.isPending) mutation.mutate(!isFavorite);
    },
  };
}
