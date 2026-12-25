import React from 'react'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from 'recharts'
import StatusBadge from '../components/StatusBadge'

export default function AnalysisPage({ activeReport }) {
  if (!activeReport) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        No active report loaded. Upload or select a report in <strong>Upload Report</strong> first.
      </div>
    )
  }

  const series = activeReport.chart_series || []

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Validation Status</div>
          <div className="mt-2"><StatusBadge status={activeReport.is_valid ? 'PASS' : 'FAIL'} /></div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Missing Values</div>
          <div className="mt-1 text-xl font-bold">{activeReport.missing_value_count}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Duplicate Records</div>
          <div className="mt-1 text-xl font-bold">{activeReport.duplicate_timestamp_count}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Isolation Forest Anomalies</div>
          <div className="mt-1 text-xl font-bold text-amber-700">{activeReport.anomaly_count}</div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Meteorological Parameter Trends</h2>
        {series.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-400">No numeric time-series columns available.</div>
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="timestamp" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="temperature" stroke="#059669" dot={false} name="Temperature" />
                <Line type="monotone" dataKey="humidity" stroke="#0284c7" dot={false} name="Humidity" />
                <Line type="monotone" dataKey="wind_speed" stroke="#0b192c" dot={false} name="Wind Speed" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Semantic Column Mapping &amp; Units</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Source Column</th>
                <th className="py-2 pr-4">Canonical Target</th>
                <th className="py-2 pr-4">Unit</th>
                <th className="py-2 pr-4">Method</th>
                <th className="py-2">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(activeReport.mapping_report || []).map((m, i) => (
                <tr key={i} className="hover:bg-slate-50">
                  <td className="py-2 pr-4 font-medium text-slate-800">{m.source}</td>
                  <td className="py-2 pr-4 text-emerald-700 font-medium">{m.target}</td>
                  <td className="py-2 pr-4 text-slate-500">{activeReport.detected_units?.[m.target] || '—'}</td>
                  <td className="py-2 pr-4 text-slate-600">{m.method}</td>
                  <td className="py-2">{(Number(m.confidence) * 100).toFixed(0)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
