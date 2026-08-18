import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { useState } from "react";

import type { PersonRow } from "../api/types";

const PAGE_SIZE = 10;

const columnHelper = createColumnHelper<PersonRow>();

const columns = [
  columnHelper.accessor("full_name", { header: "Person" }),
  columnHelper.accessor("employee_id", { header: "Employee ID" }),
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
  const [search, setSearch] = useState("");

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting, globalFilter: search },
    onSortingChange: setSorting,
    onGlobalFilterChange: setSearch,
    // Person response has no email field today — search matches name and
    // employee_id, which together are enough to find one person quickly.
    globalFilterFn: (row, _columnId, filterValue) => {
      const needle = String(filterValue).toLowerCase();
      const person = row.original;
      return person.full_name.toLowerCase().includes(needle) || person.employee_id.toLowerCase().includes(needle);
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: PAGE_SIZE } },
  });

  const filteredCount = table.getFilteredRowModel().rows.length;
  const pageCount = table.getPageCount();
  const showPagination = filteredCount > PAGE_SIZE;

  return (
    <div>
      <div className="table-toolbar">
        <input
          type="search"
          placeholder="Search by name or employee ID..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            table.setPageIndex(0);
          }}
        />
        <span className="muted">
          {filteredCount} {filteredCount === 1 ? "person" : "people"}
          {search && rows.length !== filteredCount ? ` (of ${rows.length})` : ""}
        </span>
      </div>

      {filteredCount === 0 ? (
        <p className="muted">No one matches "{search}".</p>
      ) : (
        <>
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

          {showPagination && (
            <div className="table-pagination">
              <button type="button" className="ghost" onClick={() => table.previousPage()} disabled={!table.getCanPreviousPage()}>
                ← Prev
              </button>
              <span className="muted">
                Page {table.getState().pagination.pageIndex + 1} of {pageCount}
              </span>
              <button type="button" className="ghost" onClick={() => table.nextPage()} disabled={!table.getCanNextPage()}>
                Next →
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
