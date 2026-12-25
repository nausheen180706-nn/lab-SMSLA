import React, { useEffect, useState } from 'react'
import { fetchSystemStatus } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function SettingsPage() {
  const [sys, setSys] = useState(null)

  useEffect(() => {
    fetchSystemStatus().then(setSys).catch(() => {})
  }, [])

  const executables = sys?.executables || {}

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">API Configuration</h2>
        <div className="text-xs text-slate-600">
          Backend URL:{' '}
          <code className="px-2 py-1 rounded bg-slate-100 text-slate-800">
            {import.meta.env.VITE_API_BASE_URL || 'Vite Proxy (/api -> http://127.0.0.1:8000)'}
          </code>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900 mb-4">EPA Environmental Executables</h2>
        <div className="space-y-3">
          {['aermet', 'aermap', 'aermod'].map((key) => {
            const info = executables[key]
            return (
              <div key={key} className="p-3 rounded-lg border border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold uppercase text-slate-900">{key}</div>
                  <div className="text-xs font-mono text-slate-500">{info?.path || 'Not found'}</div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-slate-600">Version: <strong>{info?.version || 'Unknown'}</strong></span>
                  <StatusBadge status={info?.found ? 'SUCCESS' : 'BLOCKED'} />
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
