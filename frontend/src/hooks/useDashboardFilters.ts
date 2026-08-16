import { useSearchParams } from "react-router-dom";

export interface DashboardFilters {
  sprint: number | null;
  squad: string | null;
  product: string | null;
  since: string | null;
  until: string | null;
  setSprint: (v: number | null) => void;
  setSquad: (v: string | null) => void;
  setProduct: (v: string | null) => void;
  setSince: (v: string | null) => void;
  setUntil: (v: string | null) => void;
  clear: () => void;
}

// Filter state lives entirely in the URL — survives refresh, shareable
// (§2.8 filter bar requirement). No local component state mirrors this.
export function useDashboardFilters(): DashboardFilters {
  const [params, setParams] = useSearchParams();

  const sprintRaw = params.get("sprint");
  const sprint = sprintRaw ? Number(sprintRaw) : null;
  const squad = params.get("squad");
  const product = params.get("product");
  const since = params.get("since");
  const until = params.get("until");

  const setOrDelete = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value === null || value === "") next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  };

  return {
    sprint,
    squad,
    product,
    since,
    until,
    setSprint: (v) => setOrDelete("sprint", v === null ? null : String(v)),
    setSquad: (v) => setOrDelete("squad", v),
    setProduct: (v) => setOrDelete("product", v),
    setSince: (v) => setOrDelete("since", v),
    setUntil: (v) => setOrDelete("until", v),
    clear: () => setParams(new URLSearchParams(), { replace: true }),
  };
}
