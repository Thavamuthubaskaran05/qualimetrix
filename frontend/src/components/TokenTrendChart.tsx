import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { TokenTrendPoint } from "../api/types";

export function TokenTrendChart({ points }: { points: TokenTrendPoint[] }) {
  const sorted = [...points].sort((a, b) => a.sprint_number - b.sprint_number);
  const rows = sorted.map((p) => ({
    sprint: `S${p.sprint_number}`,
    "Billable input": p.billable_input,
    "Cached input": p.cached_input,
    Output: p.output_tokens,
  }));

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={rows}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
        <XAxis dataKey="sprint" />
        <YAxis />
        <Tooltip />
        <Legend />
        <Line type="monotone" dataKey="Billable input" stroke="#6366f1" strokeWidth={2} />
        <Line type="monotone" dataKey="Cached input" stroke="#06b6d4" strokeWidth={2} />
        <Line type="monotone" dataKey="Output" stroke="#f59e0b" strokeWidth={2} />
      </LineChart>
    </ResponsiveContainer>
  );
}
