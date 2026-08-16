import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { ActivityTokens } from "../api/types";

export function ActivityChart({ points }: { points: ActivityTokens[] }) {
  const rows = [...points].sort((a, b) => b.total_tokens - a.total_tokens);

  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={rows} layout="vertical" margin={{ left: 24 }}>
        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
        <XAxis type="number" />
        <YAxis type="category" dataKey="activity" width={130} />
        <Tooltip formatter={(v: number) => v.toLocaleString()} />
        <Bar dataKey="total_tokens" fill="#22c55e" />
      </BarChart>
    </ResponsiveContainer>
  );
}
