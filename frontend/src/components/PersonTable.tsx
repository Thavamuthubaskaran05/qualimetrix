import { createColumnHelper, flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type SortingState } from "@tanstack/react-table";
import { useState } from "react";

import type { PersonRow } from "../api/types";

const columnHelper = createColumnHelper<PersonRow>();

const columns = [
  columnHelper.accessor("full_name", { header: "Person" }),
  columnHelper.accessor("role", { header: "Role" }),
  columnHelper.accessor("squad", { header: "Squad" }),
  columnHelper.accessor("top_model", { header: "Top model", cell: (c) => c.getValue() ?? "—" }),
  columnHelper.accessor("total_tokens", { header: "Tokens", cell: (c) => c.getValue().toLocaleString() }),
  columnHelper.accessor("cost_usd", { header: "Cost", cell: (c) => `$${c.getValue().toFixed(2)}` }),
  columnHelper.accessor("accept_rate", {
    header: "Accept rate",
    cell: (c) => (c.getValue() === null ? "—" : `${(c.getValue()! * 100).toFixed(1)}%`),
  }),
];

export function PersonTable({ rows }: { rows: PersonRow[] }) {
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
