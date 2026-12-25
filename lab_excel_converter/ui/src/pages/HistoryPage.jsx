import React, { useEffect, useState } from 'react'
import { fetchHistory } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function HistoryPage() {
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetchHistory().then(setHistory).finally(() => setLoading(false))
  }, [])

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-900 mb-4">Processing History (from logs/)</h2>
      {loading ? (
        <div className="text-sm text-slate-400">Loading history...</div>
      ) : history.length === 0 ? (
        <div className="py-8 text-center text-sm text-slate-400">No processing history recorded yet.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Timestamp</th>
                <th className="py-2 pr-4">Job ID</th>
                <th className="py-2 pr-4">Input</th>
                <th className="py-2 pr-4">AERMET</th>
                <th className="py-2 pr-4">AERMAP</th>
                <th className="py-2 pr-4">AERMOD</th>
                <th className="py-2 pr-4">Verification</th>
                <th className="py-2">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.map((h, i) => (
                <tr key={i} className="hover:bg-slate-50">
                  <td className="py-2 pr-4 text-xs text-slate-500">{h.timestamp_utc?.slice(0, 19).replace('T', ' ')}</td>
                  <td className="py-2 pr-4 font-mono text-xs">{h.job_id || h.log_file}</td>
                  <td className="py-2 pr-4 font-medium">{h.input_file?.split('\\').pop()}</td>
                  <td className="py-2 pr-4"><StatusBadge status={h.aermet_status} /></td>
                  <td className="py-2 pr-4"><StatusBadge status={h.aermap_status} /></td>
                  <td className="py-2 pr-4"><StatusBadge status={h.aermod_status || 'NOT_RUN'} /></td>
                  <td className="py-2 pr-4"><StatusBadge status={h.verification_status} /></td>
                  <td className="py-2 text-slate-600">{h.processing_time_sec}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
