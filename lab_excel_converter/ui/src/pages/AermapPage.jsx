import React, { useEffect, useState } from 'react'
import { Play, Download, CheckCircle2, AlertTriangle } from 'lucide-react'
import { fetchAermapStatus, fetchDemInfo, validateAermap, runAermap, getDownloadUrl } from '../api/client'
import StatusBadge from '../components/StatusBadge'

function parseReceptors(text) {
  return text
    .split('\n')
    .map((line) => line.split(',').map((n) => parseFloat(n.trim())))
    .filter((pair) => pair.length >= 2 && !Number.isNaN(pair[0]) && !Number.isNaN(pair[1]))
}

export default function AermapPage() {
  const [statusInfo, setStatusInfo] = useState(null)
  const [demPath, setDemPath] = useState('')
  const [demInfo, setDemInfo] = useState(null)
  const [validation, setValidation] = useState(null)
  const [utmZone, setUtmZone] = useState('44')
  const [sourceX, setSourceX] = useState('413268')
  const [sourceY, setSourceY] = useState('1448395')
  const [receptorsText, setReceptorsText] = useState('413468,1448595\n413768,1448395')
  const [result, setResult] = useState(null)
  const [stage, setStage] = useState('NOT CONFIGURED')

  useEffect(() => {
    fetchAermapStatus()
      .then((st) => {
        setStatusInfo(st)
        const defDem = st.default_dem || st.dem_files?.find((d) => d.role === 'elevation_dem')?.full_path || ''
        if (defDem) {
          setDemPath(defDem)
          setStage('READY')
          fetchDemInfo(defDem).then(setDemInfo).catch(() => {})
        }
        if (st.default_anchor?.zone) setUtmZone(String(st.default_anchor.zone))
      })
      .catch(() => {})
  }, [])

  const handleSelectDem = (path) => {
    setDemPath(path)
    setValidation(null)
    if (path) {
      fetchDemInfo(path).then(setDemInfo).catch(() => {})
    }
  }

  const buildPayload = () => {
    const z = parseInt(utmZone, 10) || 44
    const sx = parseFloat(sourceX) || 413268
    const sy = parseFloat(sourceY) || 1448395
    return {
      stem: `aermap_${Date.now()}`,
      datatype: demInfo?.datatype || 'NED',
      datafiles: demPath.trim() ? [demPath.trim()] : [],
      anchor_xy: [sx, sy, sx, sy, z, 0],
      sources: [{ id: 'STK1', type: 'POINT', x: sx, y: sy }],
      receptors: parseReceptors(receptorsText),
    }
  }

  const handleValidate = async () => {
    setStage('VALIDATING')
    try {
      const res = await validateAermap(buildPayload())
      setValidation(res)
      setStage(res.valid ? 'READY' : 'FAILED')
    } catch {
      setStage('FAILED')
    }
  }

  const handleRun = async () => {
    setStage('RUNNING')
    try {
      const res = await runAermap(buildPayload())
      setResult(res)
      setStage(res.status === 'SUCCESS' ? 'SUCCESS' : 'FAILED')
    } catch {
      setStage('FAILED')
    }
  }

  const elevDemList = (statusInfo?.dem_files || []).filter((d) => d.role === 'elevation_dem')

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm grid grid-cols-1 md:grid-cols-4 gap-4 text-sm">
        <div>
          <div className="text-xs text-slate-500">AERMAP Executable</div>
          <div className="mt-1"><StatusBadge status={statusInfo?.executable_found ? 'READY' : 'NOT CONFIGURED'} /></div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Installed Version</div>
          <div className="mt-1 font-semibold text-slate-900">{statusInfo?.version || 'Unknown'}</div>
        </div>
        <div>
          <div className="text-xs text-slate-500">DEM Validation</div>
          <div className="mt-1"><StatusBadge status={validation ? (validation.valid ? 'READY' : 'FAILED') : (demInfo?.readable ? 'READY' : 'NOT VERIFIED')} /></div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Processing Status</div>
          <div className="mt-1"><StatusBadge status={stage} /></div>
        </div>
      </div>

      {demInfo && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">DEM Terrain Dataset Metadata (Direct Raster Inspection)</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Dataset / Format</div>
              <div className="font-semibold text-slate-900 mt-0.5 truncate">{demInfo.file_name} ({demInfo.format})</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">CRS / Units</div>
              <div className="font-semibold text-slate-900 mt-0.5">{demInfo.crs}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Resolution / Compression</div>
              <div className="font-semibold text-slate-900 mt-0.5">~{demInfo.resolution_m_approx}m · {demInfo.compression}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Elevation Range (DEM)</div>
              <div className="font-semibold text-slate-900 mt-0.5">
                {demInfo.elevation_stats ? `${demInfo.elevation_stats.min_m}m to ${demInfo.elevation_stats.max_m}m` : 'Not sampled'}
              </div>
            </div>
          </div>
          {demInfo.bounds && (
            <div className="text-xs text-slate-600">
              Coverage Extent: <strong>{demInfo.bounds.min_lat}°N – {demInfo.bounds.max_lat}°N</strong>,{' '}
              <strong>{demInfo.bounds.min_lon}°E – {demInfo.bounds.max_lon}°E</strong> · NoData: <code>{demInfo.nodata}</code>
            </div>
          )}
          {demInfo.warnings?.map((w, i) => (
            <div key={i} className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{w} (Backend automatically stages an uncompressed cropped tile for AERMAP.)</span>
            </div>
          ))}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Terrain &amp; Coordinate Configuration</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <label className="md:col-span-2 text-slate-600">
            DEM Dataset in AERMAP/terrain_data/
            <select value={demPath} onChange={(e) => handleSelectDem(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white">
              <option value="">-- Select elevation DEM --</option>
              {elevDemList.map((d) => (
                <option key={d.full_path} value={d.full_path}>
                  {d.relative_path} ({(d.size_bytes / (1024 * 1024)).toFixed(1)} MB)
                </option>
              ))}
            </select>
          </label>
          <label className="text-slate-600">
            UTM Zone (WGS84)
            <input value={utmZone} onChange={(e) => setUtmZone(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <label className="text-slate-600">
            Source UTM Easting (m)
            <input value={sourceX} onChange={(e) => setSourceX(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
          <label className="text-slate-600">
            Source UTM Northing (m)
            <input value={sourceY} onChange={(e) => setSourceY(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm" />
          </label>
        </div>

        <label className="block text-xs text-slate-600">
          Receptor UTM Coordinates (X,Y per line)
          <textarea rows={3} value={receptorsText} onChange={(e) => setReceptorsText(e.target.value)} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono" />
        </label>

        <div className="flex flex-wrap gap-3">
          <button
            onClick={handleValidate}
            disabled={!demPath}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 text-slate-800 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
          >
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>Validate DEM &amp; Coverage</span>
          </button>
          <button
            onClick={handleRun}
            disabled={!statusInfo?.executable_found || !demPath || stage === 'RUNNING'}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            <span>{stage === 'RUNNING' ? 'Running AERMAP...' : 'Run AERMAP'}</span>
          </button>
        </div>

        {validation && !validation.valid && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
            {validation.errors.map((err, i) => <div key={i}>• {err}</div>)}
          </div>
        )}
      </div>

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">AERMAP Execution &amp; Verification Result</h3>
            <StatusBadge status={result.status} />
          </div>
          {(result.issues?.length > 0 || result.missing_requirements?.length > 0) && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-1">
              {[...(result.issues || []), ...(result.missing_requirements || [])]
                .filter((v, idx, arr) => arr.indexOf(v) === idx)
                .map((m, i) => <div key={i}>• {m}</div>)}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {result.receptor_file && (
              <a href={getDownloadUrl(result.receptor_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.receptor_file.name}
              </a>
            )}
            {result.source_file && (
              <a href={getDownloadUrl(result.source_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-900 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.source_file.name}
              </a>
            )}
            {result.verification_report_file && (
              <a href={getDownloadUrl(result.verification_report_file.file_id)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs">
                <Download className="w-3.5 h-3.5" /> {result.verification_report_file.name}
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
