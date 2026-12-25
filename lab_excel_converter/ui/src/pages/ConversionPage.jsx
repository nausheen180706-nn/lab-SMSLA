import React, { useEffect, useState } from 'react'
import { Play, Download, Loader2, Eye, CheckCircle2, Search } from 'lucide-react'
import {
  fetchSystemStatus,
  fetchFiles,
  fetchAermapStatus,
  fetchDemInfo,
  startConversion,
  fetchConversionStatus,
  validateAermet,
  runAermet,
  validateAermap,
  runAermap,
  previewAermap,
  validateAermod,
  runAermod,
  previewAermod,
  getDownloadUrl,
} from '../api/client'
import StatusBadge from '../components/StatusBadge'

function parseReceptors(text) {
  return text
    .split('\n')
    .map((line) => line.split(',').map((n) => parseFloat(n.trim())))
    .filter((pair) => pair.length >= 2 && !Number.isNaN(pair[0]) && !Number.isNaN(pair[1]))
}

export default function ConversionPage({ activeReport }) {
  const [sys, setSys] = useState(null)
  const [files, setFiles] = useState([])
  const [mode, setMode] = useState('both')
  const [runAermetExe, setRunAermetExe] = useState(true)

  // AERMET state
  const [aermetVal, setAermetVal] = useState(null)
  const [aermetRunRes, setAermetRunRes] = useState(null)

  // AERMAP state (auto-populated from /api/aermap/status)
  const [enableAermap, setEnableAermap] = useState(true)
  const [datatype, setDatatype] = useState('NED')
  const [demFiles, setDemFiles] = useState([])
  const [terrainPath, setTerrainPath] = useState('')
  const [demInfo, setDemInfo] = useState(null)
  const [utmZone, setUtmZone] = useState('44')
  const [aermapVal, setAermapVal] = useState(null)
  const [aermapReceptors, setAermapReceptors] = useState('413468,1448595\n413768,1448395')
  const [aermapPreviewText, setAermapPreviewText] = useState('')
  const [aermapRunRes, setAermapRunRes] = useState(null)

  // AERMOD state
  const [enableAermod, setEnableAermod] = useState(true)
  const [sfcFileId, setSfcFileId] = useState('')
  const [pflFileId, setPflFileId] = useState('')
  const [rouFileId, setRouFileId] = useState('')
  const [pollutant, setPollutant] = useState('OTHER')
  const [sourceX, setSourceX] = useState('413268')
  const [sourceY, setSourceY] = useState('1448395')
  const [emissionRate, setEmissionRate] = useState('1.0')
  const [stackHeight, setStackHeight] = useState('15.0')
  const [stackTemp, setStackTemp] = useState('373.15')
  const [exitVel, setExitVel] = useState('10.0')
  const [stackDiam, setStackDiam] = useState('1.0')
  const [aermodReceptors, setAermodReceptors] = useState('413468,1448595\n413768,1448395')
  const [aermodVal, setAermodVal] = useState(null)
  const [aermodPreviewText, setAermodPreviewText] = useState('')
  const [aermodRunRes, setAermodRunRes] = useState(null)

  // Orchestrated pipeline
  const [jobId, setJobId] = useState('')
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')

  const scanDemData = async () => {
    try {
      const st = await fetchAermapStatus()
      const elev = (st.dem_files || []).filter((d) => d.role === 'elevation_dem')
      setDemFiles(elev)
      const defDem = st.default_dem || elev[0]?.full_path || ''
      if (defDem) {
        setTerrainPath(defDem)
        const info = await fetchDemInfo(defDem)
        setDemInfo(info)
        if (info?.datatype) setDatatype(info.datatype)
      }
      if (st.default_anchor?.zone) setUtmZone(String(st.default_anchor.zone))
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    fetchSystemStatus().then(setSys).catch(() => {})
    fetchFiles()
      .then((list) => {
        setFiles(list)
        const epaSfc = list.find((f) => f.category === 'aermet_sfc')
        const epaPfl = list.find((f) => f.category === 'aermet_pfl')
        if (epaSfc) setSfcFileId(epaSfc.file_id)
        if (epaPfl) setPflFileId(epaPfl.file_id)
      })
      .catch(() => {})
    scanDemData()
  }, [])

  useEffect(() => {
    if (!jobId) return
    const timer = setInterval(async () => {
      try {
        const st = await fetchConversionStatus(jobId)
        setJob(st)
        if (st.status === 'COMPLETED' || st.status === 'FAILED') {
          clearInterval(timer)
          fetchFiles().then(setFiles).catch(() => {})
        }
      } catch (err) {
        setError(err.message)
        clearInterval(timer)
      }
    }, 1500)
    return () => clearInterval(timer)
  }, [jobId])

  const exes = sys?.executables || {}
  const epaSfcFiles = files.filter((f) => f.category === 'aermet_sfc')
  const epaPflFiles = files.filter((f) => f.category === 'aermet_pfl')
  const rouFiles = files.filter((f) => f.category === 'aermap')

  const buildAermapPayload = () => {
    const z = parseInt(utmZone, 10) || 44
    const sx = Number(sourceX) || 413268
    const sy = Number(sourceY) || 1448395
    return {
      stem: activeReport ? `${activeReport.file_name.split('.')[0]}_aermap` : 'aermap_ui_run',
      datatype,
      datafiles: terrainPath.trim() ? [terrainPath.trim()] : [],
      anchor_xy: [sx, sy, sx, sy, z, 0],
      sources: [{ id: 'STK1', type: 'POINT', x: sx, y: sy }],
      receptors: parseReceptors(aermapReceptors),
    }
  }

  const buildAermodPayload = () => ({
    stem: activeReport ? `${activeReport.file_name.split('.')[0]}_aermod` : 'aermod_ui_run',
    sfc_file_id: sfcFileId || null,
    pfl_file_id: pflFileId || null,
    aermap_rou_file_id: rouFileId || null,
    pollutant_id: pollutant,
    sources: [
      {
        id: 'STK1',
        type: 'POINT',
        x: Number(sourceX) || 413268,
        y: Number(sourceY) || 1448395,
        z: 0,
        emission_rate: Number(emissionRate) || 1.0,
        stack_height: Number(stackHeight) || 15.0,
        stack_temp_k: Number(stackTemp) || 373.15,
        exit_vel: Number(exitVel) || 10.0,
        stack_diam: Number(stackDiam) || 1.0,
      },
    ],
    receptors: parseReceptors(aermodReceptors),
  })

  const handleStart = async () => {
    if (!activeReport) return
    setError('')
    setJob(null)
    try {
      const res = await startConversion({
        job_id: activeReport.job_id,
        file_name: activeReport.file_name,
        mode,
        run_aermet_exe: runAermetExe,
        terrain_cfg: enableAermap ? buildAermapPayload() : null,
        aermod_cfg: enableAermod ? buildAermodPayload() : null,
      })
      setJobId(res.job_id)
      setJob({ status: res.status, stage: 'Queued' })
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Failed to start conversion')
    }
  }

  const aermapStatusLabel = !exes.aermap?.found
    ? 'NOT CONFIGURED'
    : terrainPath.trim()
      ? 'READY'
      : 'WAITING FOR INPUT'

  const aermodStatusLabel = !exes.aermod?.found
    ? 'NOT CONFIGURED'
    : sfcFileId && (rouFileId || aermodReceptors.trim())
      ? 'READY'
      : 'INSUFFICIENT_DATA'

  const result = job?.result

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Automated Conversion &amp; EPA Modelling Pipeline</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Active input: <span className="font-medium text-slate-800">{activeReport?.file_name || 'None selected'}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select value={mode} onChange={(e) => setMode(e.target.value)} className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white">
            <option value="both">Generate SFC + PLC</option>
            <option value="sfc">SFC Only</option>
            <option value="plc">PLC Only</option>
          </select>

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={runAermetExe} onChange={(e) => setRunAermetExe(e.target.checked)} />
            <span>AERMET</span>
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={enableAermap} onChange={(e) => setEnableAermap(e.target.checked)} />
            <span>AERMAP</span>
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={enableAermod} onChange={(e) => setEnableAermod(e.target.checked)} />
            <span>AERMOD</span>
          </label>

          <button
            onClick={handleStart}
            disabled={!activeReport || job?.status === 'RUNNING' || job?.status === 'QUEUED'}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50"
          >
            {job?.status === 'RUNNING' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>Run Complete Pipeline</span>
          </button>
        </div>
      </div>

      {error && <div className="p-4 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-sm">{error}</div>}

      {/* Section 1: AERMET */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">1. AERMET Meteorological Preprocessor</h3>
            <p className="text-xs font-mono text-slate-500">{exes.aermet?.path || 'Not found'} (v{exes.aermet?.version || '?'})</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={aermetRunRes?.status || (activeReport ? 'READY' : 'WAITING FOR INPUT')} />
            <button
              onClick={async () => {
                if (!activeReport) return
                const res = await validateAermet({ job_id: activeReport.job_id, file_name: activeReport.file_name })
                setAermetVal(res)
              }}
              disabled={!activeReport}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Validate AERMET Inputs
            </button>
            <button
              onClick={async () => {
                if (!activeReport) return
                const res = await runAermet({ job_id: activeReport.job_id, file_name: activeReport.file_name })
                setAermetRunRes(res)
                fetchFiles().then(setFiles).catch(() => {})
              }}
              disabled={!activeReport || !exes.aermet?.found}
              className="px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-medium disabled:opacity-50"
            >
              Run AERMET
            </button>
          </div>
        </div>
        {aermetVal && (
          <div className={`p-2.5 rounded-lg text-xs border ${aermetVal.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50 border-rose-200 text-rose-800'}`}>
            {aermetVal.valid ? 'AERMET inputs valid.' : aermetVal.errors.join(' ')}
          </div>
        )}
        {aermetRunRes?.issues?.map((msg, i) => (
          <div key={i} className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">{msg}</div>
        ))}
        {aermetRunRes && (
          <div className="flex flex-wrap gap-2 text-xs">
            {aermetRunRes.sfc_file && (
              <a href={getDownloadUrl(aermetRunRes.sfc_file.file_id)} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white">
                <Download className="w-3 h-3" /> {aermetRunRes.sfc_file.name}
              </a>
            )}
            {aermetRunRes.pfl_file && (
              <a href={getDownloadUrl(aermetRunRes.pfl_file.file_id)} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white">
                <Download className="w-3 h-3" /> {aermetRunRes.pfl_file.name}
              </a>
            )}
          </div>
        )}
      </div>

      {/* Section 2: AERMAP */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">2. AERMAP Terrain Preprocessor</h3>
            <p className="text-xs font-mono text-slate-500">{exes.aermap?.path || 'Not found'} (v{exes.aermap?.version || '?'})</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={aermapRunRes?.status || aermapStatusLabel} />
            <button
              onClick={scanDemData}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
            >
              <Search className="w-3.5 h-3.5" /> Scan DEM Terrain Data
            </button>
            <button
              onClick={async () => {
                const res = await validateAermap(buildAermapPayload())
                setAermapVal(res)
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Validate AERMAP Inputs
            </button>
            <button
              onClick={async () => {
                const res = await previewAermap(buildAermapPayload())
                setAermapPreviewText(res.runstream)
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
            >
              <Eye className="w-3.5 h-3.5" /> Preview Runstream
            </button>
            <button
              onClick={async () => {
                const res = await runAermap(buildAermapPayload())
                setAermapRunRes(res)
                fetchFiles().then(setFiles).catch(() => {})
              }}
              disabled={!exes.aermap?.found}
              className="px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-medium disabled:opacity-50"
            >
              Run AERMAP
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <label className="text-slate-600">
            Terrain Type
            <select value={datatype} onChange={(e) => setDatatype(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 bg-white">
              <option value="NED">NED (GeoTIFF)</option>
              <option value="DEM">DEM</option>
            </select>
          </label>
          <label className="md:col-span-2 text-slate-600">
            DEM File in AERMAP/terrain_data/
            <select value={terrainPath} onChange={(e) => setTerrainPath(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 bg-white">
              <option value="">-- Select DEM file --</option>
              {demFiles.map((d) => (
                <option key={d.full_path} value={d.full_path}>{d.relative_path}</option>
              ))}
            </select>
          </label>
          <label className="text-slate-600">
            UTM Zone
            <input value={utmZone} onChange={(e) => setUtmZone(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300" />
          </label>
        </div>

        {demInfo?.bounds && (
          <div className="text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-200">
            DEM Coverage: <strong>{demInfo.bounds.min_lat}°N–{demInfo.bounds.max_lat}°N</strong>,{' '}
            <strong>{demInfo.bounds.min_lon}°E–{demInfo.bounds.max_lon}°E</strong> · CRS: {demInfo.crs} · Compression: {demInfo.compression}
          </div>
        )}

        <label className="block text-xs text-slate-600">
          Receptor UTM Coordinates (X,Y per line)
          <textarea rows={2} value={aermapReceptors} onChange={(e) => setAermapReceptors(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 font-mono" />
        </label>

        {aermapVal && (
          <div className={`p-2.5 rounded-lg text-xs border ${aermapVal.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50 border-rose-200 text-rose-800'}`}>
            {aermapVal.valid ? 'DEM and coordinates validated within terrain coverage.' : aermapVal.errors.join(' ')}
          </div>
        )}

        {aermapPreviewText && (
          <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto">{aermapPreviewText}</pre>
        )}

        {aermapRunRes && (
          <div className="space-y-2 text-xs">
            {aermapRunRes.issues?.map((m, i) => (
              <div key={i} className="p-2 rounded bg-rose-50 text-rose-800 border border-rose-200">AERMAP {aermapRunRes.status}: {m}</div>
            ))}
            {aermapRunRes.receptor_file && (
              <a href={getDownloadUrl(aermapRunRes.receptor_file.file_id)} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white">
                <Download className="w-3 h-3" /> {aermapRunRes.receptor_file.name}
              </a>
            )}
            {aermapRunRes.log_text && (
              <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-48">{aermapRunRes.log_text}</pre>
            )}
          </div>
        )}
      </div>

      {/* Section 3: AERMOD */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">3. AERMOD Dispersion Model</h3>
            <p className="text-xs font-mono text-slate-500">{exes.aermod?.path || 'Not found'} (v{exes.aermod?.version || '?'})</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={aermodRunRes?.status || aermodStatusLabel} />
            <button
              onClick={async () => {
                const res = await validateAermod(buildAermodPayload())
                setAermodVal(res)
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Validate AERMOD Inputs
            </button>
            <button
              onClick={async () => {
                const res = await previewAermod(buildAermodPayload())
                setAermodPreviewText(res.runstream)
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
            >
              <Eye className="w-3.5 h-3.5" /> Preview Runstream
            </button>
            <button
              onClick={async () => {
                const res = await runAermod(buildAermodPayload())
                setAermodRunRes(res)
                fetchFiles().then(setFiles).catch(() => {})
              }}
              disabled={!exes.aermod?.found || !sfcFileId}
              className="px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-medium disabled:opacity-50"
            >
              Run AERMOD
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <label className="text-slate-600">
            EPA AERMET .SFC File
            <select value={sfcFileId} onChange={(e) => setSfcFileId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 bg-white">
              <option value="">-- Select EPA AERMET .SFC --</option>
              {epaSfcFiles.map((f) => <option key={f.file_id} value={f.file_id}>{f.name}</option>)}
            </select>
          </label>
          <label className="text-slate-600">
            EPA AERMET .PFL File (Optional)
            <select value={pflFileId} onChange={(e) => setPflFileId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 bg-white">
              <option value="">-- Optional EPA .PFL --</option>
              {epaPflFiles.map((f) => <option key={f.file_id} value={f.file_id}>{f.name}</option>)}
            </select>
          </label>
          <label className="text-slate-600">
            AERMAP Receptors (Optional)
            <select value={rouFileId} onChange={(e) => setRouFileId(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 bg-white">
              <option value="">-- Discrete below --</option>
              {rouFiles.map((f) => <option key={f.file_id} value={f.file_id}>{f.name}</option>)}
            </select>
          </label>
          <label className="text-slate-600">
            Pollutant ID
            <input value={pollutant} onChange={(e) => setPollutant(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300" />
          </label>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-3 text-xs">
          <label className="text-slate-600">Source X<input value={sourceX} onChange={(e) => setSourceX(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Source Y<input value={sourceY} onChange={(e) => setSourceY(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Rate (g/s)<input value={emissionRate} onChange={(e) => setEmissionRate(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Height (m)<input value={stackHeight} onChange={(e) => setStackHeight(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Temp (K)<input value={stackTemp} onChange={(e) => setStackTemp(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Vel (m/s)<input value={exitVel} onChange={(e) => setExitVel(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
          <label className="text-slate-600">Diam (m)<input value={stackDiam} onChange={(e) => setStackDiam(e.target.value)} className="mt-1 w-full px-2 py-1.5 rounded border border-slate-300" /></label>
        </div>

        <label className="block text-xs text-slate-600">
          Discrete Receptors (X,Y per line)
          <textarea rows={2} value={aermodReceptors} onChange={(e) => setAermodReceptors(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 font-mono" />
        </label>

        {aermodVal && (
          <div className={`p-2.5 rounded-lg text-xs border ${aermodVal.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50 border-rose-200 text-rose-800'}`}>
            {aermodVal.valid ? 'AERMOD inputs validated and ready.' : aermodVal.errors.join(' ')}
          </div>
        )}

        {aermodPreviewText && (
          <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto">{aermodPreviewText}</pre>
        )}

        {aermodRunRes && (
          <div className="space-y-2 text-xs">
            {aermodRunRes.concentration_summary?.max_concentration != null && (
              <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-900">
                Peak Concentration: <strong>{aermodRunRes.concentration_summary.max_concentration}</strong> ({aermodRunRes.concentration_summary.record_count} records)
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              {aermodRunRes.plot_files?.map((pf) => (
                <a key={pf.file_id} href={getDownloadUrl(pf.file_id)} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white">
                  <Download className="w-3 h-3" /> {pf.name}
                </a>
              ))}
              {aermodRunRes.out_file && (
                <a href={getDownloadUrl(aermodRunRes.out_file.file_id)} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white">
                  <Download className="w-3 h-3" /> {aermodRunRes.out_file.name}
                </a>
              )}
            </div>
            {aermodRunRes.log_text && (
              <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-48">{aermodRunRes.log_text}</pre>
            )}
          </div>
        )}
      </div>

      {/* 11-Stage Pipeline Result */}
      {job && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-slate-800">Pipeline Job: {jobId}</div>
            <StatusBadge status={result?.status || job.status} />
          </div>
          {job.error && <div className="p-3 rounded-lg bg-rose-50 text-rose-700 text-xs">{job.error}</div>}

          {result?.stage_results?.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 uppercase">
                    <th className="py-2 pr-3">Stage</th>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Return Code</th>
                    <th className="py-2">Details / Errors</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.stage_results.map((st) => (
                    <tr key={st.stage}>
                      <td className="py-2 pr-3 font-semibold">{st.stage}</td>
                      <td className="py-2 pr-3 font-medium text-slate-800">{st.name}</td>
                      <td className="py-2 pr-3"><StatusBadge status={st.status} /></td>
                      <td className="py-2 pr-3">{st.return_code ?? '—'}</td>
                      <td className="py-2 text-rose-700">{(st.errors || []).join('; ') || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {result?.downloads?.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-2">
              {result.downloads.map((f) => (
                <a
                  key={f.file_id}
                  href={getDownloadUrl(f.file_id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-medium hover:bg-navy-800"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{f.name}</span>
                </a>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
