import React, { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { RefreshCw } from 'lucide-react'
import { fetchVerificationReport, runVerification } from '../api/client'
import StatusBadge from '../components/StatusBadge'

const TABS = ['SFC', 'PFL', 'PLC', 'AERMAP', 'AERMOD']

export default function VerificationPage() {
  const [report, setReport] = useState(null)
  const [tab, setTab] = useState('SFC')
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    fetchVerificationReport('latest').then(setReport).finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [])

  const handleRun = async () => {
    setLoading(true)
    try {
      const res = await runVerification()
      setReport(res)
    } finally {
      setLoading(false)
    }
  }

  const comparisons = report?.comparisons || []
  const activeComp = comparisons.find((c) => String(c.file_type).toUpperCase() === tab)
  const fieldMetrics = Object.entries(activeComp?.numeric?.fields || {}).map(([name, info]) => ({
    field: name,
    mae: info.metrics?.mae ?? 0,
    rmse: info.metrics?.rmse ?? 0,
    max_error: info.metrics?.max_abs_error ?? 0,
  }))

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h2 className="text-sm font-semibold text-slate-900">Automated Verifier Report</h2>
          <StatusBadge status={report?.status || 'NOT VERIFIED'} />
        </div>
        <button
          onClick={handleRun}
          disabled={loading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>Run Verification</span>
        </button>
      </div>

      <div className="flex gap-2 border-b border-slate-200">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t ? 'border-emerald-600 text-emerald-700' : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {t} Comparison
          </button>
        ))}
      </div>

      {!activeComp ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-400">
          No {tab} comparison pair available (Status: NOT VERIFIED).
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Status</div>
              <div className="mt-2"><StatusBadge status={activeComp.passed ? 'PASS' : 'FAIL'} /></div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Expected Rows</div>
              <div className="mt-1 text-xl font-bold">{activeComp.structural?.expected_rows ?? 0}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Actual Rows</div>
              <div className="mt-1 text-xl font-bold">{activeComp.structural?.actual_rows ?? 0}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Rows Compared</div>
              <div className="mt-1 text-xl font-bold">{activeComp.numeric?.rows_compared ?? 0}</div>
            </div>
          </div>

          {fieldMetrics.length > 0 && (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-slate-800 mb-4">Field-wise Error Metrics (MAE / RMSE / Max Error)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={fieldMetrics}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="field" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="mae" name="MAE" fill="#059669" />
                    <Bar dataKey="rmse" name="RMSE" fill="#0284c7" />
                    <Bar dataKey="max_error" name="Max Abs Error" fill="#0b192c" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
