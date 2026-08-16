import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { SpendByModelPoint } from "../api/types";

const PALETTE = ["#6366f1", "#22c55e", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#84cc16"];

export function SpendByModelChart({ points }: { points: SpendByModelPoint[] }) {
  const modelKeys = Array.from(new Set(points.map((p) => p.model_key))).sort();
  const sprintNumbers = Array.from(new Set(points.map((p) => p.sprint_number))).sort((a, b) => a - b);

  const rows = sprintNumbers.map((sprint_number) => {
    const row: Record<string, number | string> = { sprint: `S${sprint_number}` };
    for (const model of modelKeys) {
      const match = points.find((p) => p.sprint_number === sprint_number && p.model_key === model);
      row[model] = match ? Number(match.cost_usd.toFixed(2)) : 0;
    }
    return row;
  });

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={rows}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
        <XAxis dataKey="sprint" />
        <YAxis tickFormatter={(v) => `$${v}`} />
        <Tooltip formatter={(v: number) => `$${v.toFixed(2)}`} />
        <Legend />
        {modelKeys.map((model, i) => (
          <Bar key={model} dataKey={model} stackId="cost" fill={PALETTE[i % PALETTE.length]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
