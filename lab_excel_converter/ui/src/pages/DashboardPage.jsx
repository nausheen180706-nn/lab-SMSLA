import React, { useCallback, useEffect, useState } from 'react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  CartesianGrid,
} from 'recharts'
import { FileSpreadsheet, CheckCircle2, XCircle, Clock, FileCode2, AlertTriangle, RefreshCw } from 'lucide-react'
import { fetchHealth, fetchSystemStatus, fetchHistory } from '../api/client'
import StatusBadge from '../components/StatusBadge'

const PIE_COLORS = ['#059669', '#e11d48', '#64748b']

function formatApiError(err) {
  const status = err?.response?.status
  const detail = err?.response?.data?.detail
  if (detail) return detail
  if (status === 500) {
    return 'Backend API unreachable or returned HTTP 500. Ensure FastAPI (uvicorn main:app --reload) is running on port 8000.'
  }
  return err?.message || 'Failed to reach backend API'
}

export default function DashboardPage() {
  const [health, setHealth] = useState(null)
  const [status, setStatus] = useState(null)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState([])

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    const nextErrors = []
    const [healthRes, statusRes, historyRes] = await Promise.allSettled([
      fetchHealth(),
      fetchSystemStatus(),
      fetchHistory(),
    ])

    if (healthRes.status === 'fulfilled') setHealth(healthRes.value)
    else nextErrors.push(`Health check: ${formatApiError(healthRes.reason)}`)

    if (statusRes.status === 'fulfilled') setStatus(statusRes.value)
    else nextErrors.push(`System status: ${formatApiError(statusRes.reason)}`)

    if (historyRes.status === 'fulfilled') setHistory(Array.isArray(historyRes.value) ? historyRes.value : [])
    else nextErrors.push(`Processing history: ${formatApiError(historyRes.reason)}`)

    setErrors(nextErrors)
    setLoading(false)
  }, [])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const m = status?.metrics || {}
  const exes = status?.executables || {}
  const kpis = [
    { label: 'Uploaded Reports', value: m.uploaded_reports ?? 0, icon: FileSpreadsheet, tone: 'text-navy-800' },
    { label: 'Successful Conversions', value: m.successful_conversions ?? 0, icon: CheckCircle2, tone: 'text-emerald-600' },
    { label: 'Failed Conversions', value: m.failed_conversions ?? 0, icon: XCircle, tone: 'text-rose-600' },
    { label: 'Pending Verifications', value: m.pending_verifications ?? 0, icon: Clock, tone: 'text-amber-600' },
    { label: 'Generated SFC Files', value: m.generated_sfc ?? 0, icon: FileCode2, tone: 'text-sky-700' },
    { label: 'Generated PFL Files', value: m.generated_pfl ?? 0, icon: FileCode2, tone: 'text-teal-700' },
    { label: 'Generated PLC Files', value: m.generated_plc ?? 0, icon: FileCode2, tone: 'text-indigo-700' },
  ]

  const monthlyMap = {}
  history.forEach((h) => {
    const month = (h.timestamp_utc || '').slice(0, 7) || 'Unknown'
    if (!monthlyMap[month]) monthlyMap[month] = { month, runs: 0, anomalies: 0 }
    monthlyMap[month].runs += 1
    monthlyMap[month].anomalies += Number(h.anomaly_count || 0)
  })
  const monthlyData = Object.values(monthlyMap).reverse()

  const verificationPie = [
    { name: 'PASS', value: m.successful_conversions ?? 0 },
    { name: 'FAIL', value: m.failed_conversions ?? 0 },
    { name: 'NOT VERIFIED', value: m.pending_verifications ?? 0 },
  ].filter((d) => d.value > 0)

  return (
    <div className="space-y-6">
      {errors.length > 0 && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="font-semibold flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>Some backend endpoints could not be loaded</span>
            </div>
            <ul className="text-xs list-disc list-inside text-rose-700">
              {errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </div>
          <button
            onClick={loadDashboard}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-700 text-white text-xs font-semibold hover:bg-rose-800"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Retry</span>
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-500">Backend Health</div>
            <div className="text-sm font-semibold text-slate-900 mt-0.5">
              {health?.status === 'ok' ? `API v${health.version}` : loading ? 'Checking...' : 'Unavailable'}
            </div>
          </div>
          <StatusBadge status={health?.status === 'ok' ? 'SUCCESS' : 'BLOCKED'} />
        </div>
        {['aermet', 'aermap', 'aermod'].map((key) => (
          <div key={key} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex items-center justify-between">
            <div>
              <div className="text-xs text-slate-500 uppercase">{key} Executable</div>
              <div className="text-sm font-semibold text-slate-900 mt-0.5">
                {exes[key]?.version ? `Version ${exes[key].version}` : loading ? 'Checking...' : 'Unknown'}
              </div>
            </div>
            <StatusBadge status={exes[key]?.found ? 'SUCCESS' : 'BLOCKED'} />
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-4">
        {kpis.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">{label}</span>
              <Icon className={`w-4 h-4 ${tone}`} />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{loading ? '—' : value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-4">Monthly Processing &amp; Anomaly Activity</h2>
          {monthlyData.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-sm text-slate-400">
              No pipeline runs recorded yet. Upload a report to begin.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthlyData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="runs" name="Pipeline Runs" fill="#059669" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="anomalies" name="Detected Anomalies" fill="#0b192c" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-4">Verification Performance</h2>
          {verificationPie.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-sm text-slate-400 text-center px-4">
              No verification runs recorded yet.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={verificationPie} dataKey="value" nameKey="name" innerRadius={48} outerRadius={80} paddingAngle={3}>
                    {verificationPie.map((entry, idx) => (
                      <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Recent Pipeline Runs</h2>
        {history.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-400 flex flex-col items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-slate-300" />
            <span>No processing logs found in logs/.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2.5 pr-4">Input File</th>
                  <th className="py-2.5 pr-4">Observations</th>
                  <th className="py-2.5 pr-4">Missing</th>
                  <th className="py-2.5 pr-4">Anomalies</th>
                  <th className="py-2.5 pr-4">AERMET</th>
                  <th className="py-2.5 pr-4">Verification</th>
                  <th className="py-2.5">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.slice(0, 8).map((item, idx) => (
                  <tr key={idx} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-4 font-medium text-slate-800">{item.input_file?.split('\\').pop()}</td>
                    <td className="py-2.5 pr-4">{item.observation_count}</td>
                    <td className="py-2.5 pr-4">{item.missing_value_count}</td>
                    <td className="py-2.5 pr-4">{item.anomaly_count}</td>
                    <td className="py-2.5 pr-4"><StatusBadge status={item.aermet_status} /></td>
                    <td className="py-2.5 pr-4"><StatusBadge status={item.verification_status} /></td>
                    <td className="py-2.5 text-slate-500">{item.processing_time_sec}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
