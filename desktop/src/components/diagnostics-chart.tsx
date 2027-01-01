import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Diagnostic } from '../lib/api'

export default function DiagnosticsChart({ diagnostics }: { diagnostics: Diagnostic[] }) {
  const passed = diagnostics.filter((item) => item.status === 'ok').length
  return (
    <div
      className="diag-chart"
      role="img"
      aria-label={`Diagnostic checks: ${passed} passed, ${diagnostics.length - passed} with warnings. Details are listed below.`}
    >
      <ResponsiveContainer width="100%" height={132}>
        <BarChart
          data={diagnostics.map((item) => ({
            name: item.name,
            value: 1,
            status: item.status,
          }))}
          layout="vertical"
          margin={{ top: 0, right: 8, bottom: 0, left: 0 }}
        >
          <XAxis type="number" domain={[0, 1]} hide />
          <YAxis
            type="category"
            dataKey="name"
            width={92}
            tick={{ fill: 'var(--text-muted)', fontSize: 10 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: 'transparent' }}
            contentStyle={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: 9,
              color: 'var(--text)',
              fontSize: 11,
            }}
            formatter={(_value, _name, item) => [
              item?.payload?.status ?? '',
              item?.payload?.name ?? '',
            ]}
          />
          <Bar dataKey="value" barSize={10} radius={[0, 6, 6, 0]}>
            {diagnostics.map((item) => (
              <Cell
                key={item.name}
                fill={item.status === 'ok' ? 'var(--success)' : 'var(--warning)'}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
