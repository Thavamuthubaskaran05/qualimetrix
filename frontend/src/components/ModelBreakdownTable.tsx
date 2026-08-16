import { createColumnHelper, flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type SortingState } from "@tanstack/react-table";
import { useState } from "react";

import type { ModelBreakdownRow } from "../api/types";

const columnHelper = createColumnHelper<ModelBreakdownRow>();

const columns = [
  columnHelper.accessor("model_key", { header: "Model" }),
  columnHelper.accessor("vendor", { header: "Vendor" }),
  columnHelper.accessor("total_tokens", { header: "Tokens", cell: (c) => c.getValue().toLocaleString() }),
  columnHelper.accessor("request_count", { header: "Requests", cell: (c) => c.getValue().toLocaleString() }),
  columnHelper.accessor("cost_usd", { header: "Cost", cell: (c) => `$${c.getValue().toFixed(2)}` }),
  columnHelper.accessor((row) => (row.total_tokens > 0 ? row.cost_usd / (row.total_tokens / 1e6) : null), {
    id: "cost_per_mtok",
    header: "Cost / Mtok",
    cell: (c) => (c.getValue() === null ? "—" : `$${c.getValue()!.toFixed(2)}`),
  }),
  columnHelper.accessor("avg_latency_ms", {
    header: "Avg latency",
    cell: (c) => (c.getValue() === null ? "—" : `${Math.round(c.getValue()!)} ms`),
  }),
  columnHelper.accessor("accept_rate", {
    header: "Accept rate",
    cell: (c) => (c.getValue() === null ? "—" : `${(c.getValue()! * 100).toFixed(1)}%`),
  }),
];

export function ModelBreakdownTable({ rows }: { rows: ModelBreakdownRow[] }) {
  const [sorting, setSorting] = useState<SortingState>([{ id: "cost_usd", desc: true }]);
  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <table className="data-table">
      <thead>
        {table.getHeaderGroups().map((hg) => (
          <tr key={hg.id}>
            {hg.headers.map((header) => (
              <th key={header.id} onClick={header.column.getToggleSortingHandler()} className="sortable">
                {flexRender(header.column.columnDef.header, header.getContext())}
                {{ asc: " ▲", desc: " ▼" }[header.column.getIsSorted() as string] ?? ""}
              </th>
            ))}
          </tr>
        ))}
      </thead>
      <tbody>
        {table.getRowModel().rows.map((row) => (
          <tr key={row.id}>
            {row.getVisibleCells().map((cell) => (
              <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
