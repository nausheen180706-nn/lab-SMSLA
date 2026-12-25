import React, { useEffect, useState } from 'react'
import { Play, Download } from 'lucide-react'
import { fetchSystemStatus, fetchFiles, runAermod, getDownloadUrl } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function AermodPage() {
  const [sys, setSys] = useState(null)
  const [files, setFiles] = useState([])
  const [sfcId, setSfcId] = useState('')
  const [rouId, setRouId] = useState('')
  const [pollutant, setPollutant] = useState('OTHER')
  const [sourceX, setSourceX] = useState('500000')
  const [sourceY, setSourceY] = useState('4000000')
  const [emissionRate, setEmissionRate] = useState('1.0')
  const [receptorsText, setReceptorsText] = useState('500100,4000100')
  const [result, setResult] = useState(null)
  const [running, setRunning] = useState(false)

  useEffect(() => {
    fetchSystemStatus().then(setSys).catch(() => {})
    fetchFiles().then(setFiles).catch(() => {})
  }, [])

  const exe = sys?.executables?.aermod
  const sfcFiles = files.filter((f) => f.extension === '.sfc')
  const rouFiles = files.filter((f) => f.category === 'aermap')

  const inputsReady = Boolean(exe?.found && sfcId && (rouId || receptorsText.trim()))

  const handleRun = async () => {
    setRunning(true)
    const receptors = receptorsText
      .split('\n')
      .map((line) => line.split(',').map((n) => parseFloat(n.trim())))
      .filter((pair) => pair.length >= 2 && !Number.isNaN(pair[0]) && !Number.isNaN(pair[1]))
    try {
      const res = await runAermod({
        sfc_file_id: sfcId || null,
        aermap_rou_file_id: rouId || null,
        pollutant_id: pollutant,
        sources: [{ id: 'STK1', type: 'POINT', x: Number(sourceX), y: Number(sourceY), z: 0, emission_rate: Number(emissionRate) }],
        receptors,
      })
      setResult(res)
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
        <h2 className="text-sm font-semibold text-slate-900">Dispersion Model Inputs</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <label className="text-xs text-slate-600">
            AERMET Surface (.SFC) File
            <select value={sfcId} onChange={(e) => setSfcId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white">
              <option value="">-- Select SFC file --</option>
              {sfcFiles.map((f) => <option key={f.file_id} value={f.file_id}>{f.name}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            AERMAP Receptor File (Optional)
            <select value={rouId} onChange={(e) => setRouId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white">
              <option value="">-- Use discrete receptors below --</option>
              {rouFiles.map((f) => <option key={f.file_id} value={f.file_id}>{f.name}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            Pollutant ID
            <input value={pollutant} onChange={(e) => setPollutant(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="text-xs text-slate-600">
            Source X (m)
            <input value={sourceX} onChange={(e) => setSourceX(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Source Y (m)
            <input value={sourceY} onChange={(e) => setSourceY(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-xs text-slate-600">
            Emission Rate (g/s)
            <input value={emissionRate} onChange={(e) => setEmissionRate(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
        </div>

        <label className="block text-xs text-slate-600">
          Discrete Receptors (X,Y per line)
          <textarea rows={2} value={receptorsText} onChange={(e) => setReceptorsText(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono" />
        </label>

        <button
          onClick={handleRun}
          disabled={!inputsReady || running}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          <span>{running ? 'Running AERMOD...' : 'Run AERMOD'}</span>
        </button>
        {!sfcId && <p className="text-xs text-amber-700">Select a validated .SFC meteorological file to enable AERMOD execution.</p>}
      </div>

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">AERMOD Execution Result</h3>
            <StatusBadge status={result.status} />
          </div>
          {result.missing_requirements?.length > 0 && (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
              {result.missing_requirements.map((m, i) => <div key={i}>• {m}</div>)}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {result.plot_files?.map((pf) => (
              <a key={pf.file_id} href={getDownloadUrl(pf.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {pf.name}
              </a>
            ))}
            {result.out_file && (
              <a href={getDownloadUrl(result.out_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.out_file.name}
              </a>
            )}
          </div>
          {result.log_text && (
            <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-60">{result.log_text}</pre>
          )}
        </div>
      )}
    </div>
  )
}
