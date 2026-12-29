import { useSearchParams } from "react-router-dom";

/** Search, status and page live in the URL next to `tab`. */
export function useAdminFilters() {
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page"));
  return {
    q: params.get("q") ?? "",
    status: params.get("status"),
    page: Number.isInteger(page) && page > 0 ? page : 1,
    set: (changes: Record<string, string | null>) => {
      const next = new URLSearchParams(params);
      next.delete("page");
      for (const [name, value] of Object.entries(changes)) {
        if (value) next.set(name, value);
        else next.delete(name);
      }
      setParams(next, { preventScrollReset: true });
    },
  };
}
