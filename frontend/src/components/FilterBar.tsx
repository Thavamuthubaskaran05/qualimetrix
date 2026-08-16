import { useQuery } from "@tanstack/react-query";

import { api } from "../api/client";
import type { DashboardFilters } from "../hooks/useDashboardFilters";

export function FilterBar({ filters }: { filters: DashboardFilters }) {
  const { data } = useQuery({ queryKey: ["filters"], queryFn: api.filters });

  return (
    <div className="filter-bar">
      <label>
        Sprint
        <select
          value={filters.sprint ?? ""}
          onChange={(e) => filters.setSprint(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">All sprints</option>
          {data?.sprints.map((s) => (
            <option key={s.sprint_number} value={s.sprint_number}>
              {s.name}
            </option>
          ))}
        </select>
      </label>

      <label>
        Squad
        <select value={filters.squad ?? ""} onChange={(e) => filters.setSquad(e.target.value || null)}>
          <option value="">All squads</option>
          {data?.squads.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>

      <label>
        Product
        <select value={filters.product ?? ""} onChange={(e) => filters.setProduct(e.target.value || null)}>
          <option value="">All products</option>
          {data?.products.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>

      <label>
        From
        <input type="date" value={filters.since ?? ""} onChange={(e) => filters.setSince(e.target.value || null)} />
      </label>

      <label>
        To
        <input type="date" value={filters.until ?? ""} onChange={(e) => filters.setUntil(e.target.value || null)} />
      </label>

      <button type="button" className="ghost" onClick={filters.clear}>
        Clear filters
      </button>
    </div>
  );
}
