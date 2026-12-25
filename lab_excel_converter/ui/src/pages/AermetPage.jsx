import React, { useEffect, useState } from 'react'
import { Play, Download } from 'lucide-react'
import { fetchSystemStatus, runAermet, getDownloadUrl } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function AermetPage({ activeReport }) {
  const [sys, setSys] = useState(null)
  const [siteId, setSiteId] = useState('99999')
  const [lat, setLat] = useState('00.00N')
  const [lon, setLon] = useState('000.00E')
  const [anemH, setAnemH] = useState('10.0')
  const [result, setResult] = useState(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchSystemStatus().then(setSys).catch(() => {})
  }, [])

  const exe = sys?.executables?.aermet

  const handleRun = async () => {
    if (!activeReport) return
    setRunning(true)
    setError('')
    try {
      const res = await runAermet({
        job_id: activeReport.job_id,
        file_name: activeReport.file_name,
        site_id: siteId,
        latitude: lat,
        longitude: lon,
        anemometer_height_m: parseFloat(anemH) || 10.0,
      })
      setResult(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'AERMET execution failed')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
        <div>
          <div className="text-xs text-slate-500">Executable Status</div>
          <div className="mt-1"><StatusBadge status={exe?.found ? 'SUCCESS' : 'BLOCKED'} /></div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Installed Version</div>
          <div className="mt-1 font-semibold text-slate-900">{exe?.version || 'Unknown'}</div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Executable Path</div>
          <div className="mt-1 text-xs font-mono text-slate-600 truncate">{exe?.path || 'Not found'}</div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Station Configuration &amp; Execution</h2>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <label className="text-xs text-slate-600">
            Site ID
            <input value={siteId} onChange={(e) => setSiteId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Latitude
            <input value={lat} onChange={(e) => setLat(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Longitude
            <input value={lon} onChange={(e) => setLon(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Anemometer Height (m)
            <input value={anemH} onChange={(e) => setAnemH(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
        </div>
        <button
          onClick={handleRun}
          disabled={!activeReport || !exe?.found || running}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          <span>{running ? 'Running AERMET...' : 'Run AERMET'}</span>
        </button>
        {!activeReport && <p className="text-xs text-amber-700">Select or upload a weather report first.</p>}
        {error && <p className="text-xs text-rose-600">{error}</p>}
      </div>

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">AERMET Execution Result</h3>
            <StatusBadge status={result.status} />
          </div>
          <div className="flex flex-wrap gap-3 text-xs">
            <span>Exit Code: <strong>{result.exit_code}</strong></span>
            <span>Time: <strong>{result.execution_time_sec?.toFixed(2)}s</strong></span>
            <span>SFC Valid: <strong>{String(result.sfc_valid)}</strong></span>
            <span>PFL Valid: <strong>{String(result.pfl_valid)}</strong></span>
          </div>
          {result.missing_requirements?.length > 0 && (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
              {result.missing_requirements.map((m, i) => <div key={i}>• {m}</div>)}
            </div>
          )}
          <div className="flex gap-2">
            {result.sfc_file && (
              <a href={getDownloadUrl(result.sfc_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.sfc_file.name}
              </a>
            )}
            {result.pfl_file && (
              <a href={getDownloadUrl(result.pfl_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.pfl_file.name}
              </a>
            )}
          </div>
          {result.message_text && (
            <div>
              <div className="text-xs font-semibold text-slate-700 mb-1">MSG Log</div>
              <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-60">{result.message_text}</pre>
            </div>
          )}
          {result.report_text && (
            <div>
              <div className="text-xs font-semibold text-slate-700 mb-1">RPT Log</div>
              <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-60">{result.report_text}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
