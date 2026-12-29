import React, { useCallback, useEffect, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import {
  Leaf,
  UploadCloud,
  FolderOpen,
  FileSpreadsheet,
  Settings,
  ArrowRight,
  Download,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from 'lucide-react'
import {
  uploadReport,
  startConversion,
  fetchConversionStatus,
  getDownloadUrl,
} from './api/client'
import StatusBadge from './components/StatusBadge'

export default function App() {
  const [report, setReport] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [mode, setMode] = useState('sfc') // 'sfc' | 'plc' | 'both'
  const [jobId, setJobId] = useState('')
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')

  const onDrop = useCallback(async (acceptedFiles) => {
    if (!acceptedFiles?.length) return
    setError('')
    setJob(null)
    setJobId('')
    setUploading(true)
    setUploadProgress(0)
    try {
      const res = await uploadReport(acceptedFiles[0], setUploadProgress)
      setReport(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Failed to upload file')
    } finally {
      setUploading(false)
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    onDrop,
    multiple: false,
    noClick: true,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
      'text/csv': ['.csv'],
    },
  })

  useEffect(() => {
    if (!jobId) return
    const timer = setInterval(async () => {
      try {
        const st = await fetchConversionStatus(jobId)
        setJob(st)
        if (st.status === 'COMPLETED' || st.status === 'FAILED') {
          clearInterval(timer)
        }
      } catch (err) {
        setError(err.message || 'Failed to check conversion status')
        clearInterval(timer)
      }
    }, 1200)
    return () => clearInterval(timer)
  }, [jobId])

  const handleConvert = async () => {
    if (!report) return
    setError('')
    setJob(null)
    try {
      const res = await startConversion({
        job_id: report.job_id,
        file_name: report.file_name,
        mode,
        run_aermet_exe: true,
      })
      setJobId(res.job_id)
      setJob({ status: res.status, stage: 'Queued for conversion...' })
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Conversion failed to start')
    }
  }

  const isRunning = job?.status === 'QUEUED' || job?.status === 'RUNNING'
  const result = job?.result

  return (
    <div className="min-h-screen flex flex-col bg-gradient-to-b from-[#eef0fb] via-[#f4f5fc] to-[#e9ecf9] text-slate-900">
      {/* Top Bar */}
      <header className="bg-gradient-to-r from-[#1a1540] via-[#271e5c] to-[#4c2889] text-white shadow-md">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-full bg-white/10 border border-white/20 flex items-center justify-center">
              <Leaf className="w-5 h-5 text-emerald-300" />
            </div>
            <div className="leading-tight">
              <div className="text-lg font-bold tracking-wide">SMSLA</div>
              <div className="text-[11px] text-indigo-200">Environmental Report Converter</div>
            </div>
          </div>

          <div className="hidden sm:flex items-center gap-2 text-xs text-indigo-100 font-medium">
            <Leaf className="w-4 h-4 text-emerald-300" />
            <span>Clean Air. Better Tomorrow.</span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 px-4 py-10">
        {/* Hero */}
        <div className="max-w-3xl mx-auto text-center mb-8">
          <div className="w-14 h-14 mx-auto mb-4 rounded-2xl bg-gradient-to-br from-[#6d28d9] to-[#4f46e5] shadow-lg shadow-indigo-500/25 flex items-center justify-center text-white">
            <UploadCloud className="w-7 h-7" />
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-[#161538] tracking-tight">
            Excel to AERMOD Format Converter
          </h1>
          <p className="mt-2 text-sm sm:text-base text-slate-600">
            Convert SMSLA Weather Station Reports into .SFC and .PLC files
          </p>
          <div className="w-20 h-1 bg-[#5b21b6] rounded-full mx-auto mt-4 opacity-80" />
        </div>

        {/* Converter Card */}
        <div className="max-w-4xl mx-auto bg-white rounded-2xl shadow-xl shadow-indigo-950/5 border border-slate-200/80 p-6 sm:p-8 space-y-7">
          {/* Step 1 */}
          <section>
            <div className="flex items-center gap-2.5 mb-3">
              <span className="w-6 h-6 rounded-full bg-[#5b21b6] text-white text-xs font-bold flex items-center justify-center">
                1
              </span>
              <h2 className="text-base font-bold text-slate-800">Upload Excel File</h2>
            </div>

            <div
              {...getRootProps()}
              className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
                isDragActive
                  ? 'border-[#5b21b6] bg-indigo-50/60'
                  : 'border-slate-300 bg-slate-50/50 hover:border-[#6d28d9]'
              }`}
            >
              <input {...getInputProps()} />
              <div className="w-12 h-12 mx-auto mb-3 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center">
                <FileSpreadsheet className="w-6 h-6 text-emerald-700" />
              </div>

              {report ? (
                <div className="space-y-2">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
                    <CheckCircle2 className="w-4 h-4" />
                    <span>{report.file_name}</span>
                  </div>
                  <p className="text-xs text-slate-500">
                    {(report.file_size_bytes / 1024).toFixed(1)} KB · {report.row_count} rows ·{' '}
                    {report.detected_parameters?.length || 0} parameters detected
                  </p>
                  <button
                    type="button"
                    onClick={open}
                    className="mt-1 inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#4c1d95] text-white text-xs font-semibold hover:bg-[#5b21b6]"
                  >
                    <FolderOpen className="w-3.5 h-3.5" />
                    <span>Choose Another File</span>
                  </button>
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-sm font-semibold text-slate-800">
                    Drag &amp; Drop your Excel file here
                  </p>
                  <p className="text-xs text-slate-400">or</p>
                  <button
                    type="button"
                    onClick={open}
                    disabled={uploading}
                    className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#4c1d95] text-white text-sm font-semibold shadow-sm hover:bg-[#5b21b6] disabled:opacity-50"
                  >
                    <FolderOpen className="w-4 h-4" />
                    <span>{uploading ? `Uploading ${uploadProgress}%...` : 'Browse Files'}</span>
                  </button>
                  <p className="text-xs text-slate-400 pt-1">
                    Supported format: .xlsx, .xls, .csv
                  </p>
                </div>
              )}
            </div>
          </section>

          {/* Step 2 */}
          <section>
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2.5">
                <span className="w-6 h-6 rounded-full bg-[#5b21b6] text-white text-xs font-bold flex items-center justify-center">
                  2
                </span>
                <h2 className="text-base font-bold text-slate-800">Select Output Format</h2>
              </div>
              <button
                type="button"
                onClick={() => setMode('both')}
                className={`text-xs font-semibold px-3 py-1 rounded-full border transition-colors ${
                  mode === 'both'
                    ? 'bg-[#5b21b6] text-white border-[#5b21b6]'
                    : 'bg-white text-slate-600 border-slate-300 hover:border-[#5b21b6]'
                }`}
              >
                Generate Both (.SFC + .PLC)
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <button
                type="button"
                onClick={() => setMode('sfc')}
                className={`flex items-center justify-between p-4 rounded-xl border-2 text-left transition-all ${
                  mode === 'sfc' || mode === 'both'
                    ? 'border-[#5b21b6] bg-indigo-50/40 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                <div className="flex items-center gap-3.5">
                  <div className="w-11 h-11 rounded-lg bg-indigo-100 text-[#4c1d95] flex items-center justify-center font-extrabold text-xs">
                    SFC
                  </div>
                  <div>
                    <div className="text-sm font-bold text-slate-900">Generate .SFC File</div>
                    <div className="text-xs text-slate-500">For AERMET Input</div>
                  </div>
                </div>
                <span
                  className={`w-5 h-5 rounded-full border-2 flex items-center justify-center ${
                    mode === 'sfc' || mode === 'both' ? 'border-[#5b21b6]' : 'border-slate-300'
                  }`}
                >
                  {(mode === 'sfc' || mode === 'both') && (
                    <span className="w-2.5 h-2.5 rounded-full bg-[#5b21b6]" />
                  )}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setMode('plc')}
                className={`flex items-center justify-between p-4 rounded-xl border-2 text-left transition-all ${
                  mode === 'plc' || mode === 'both'
                    ? 'border-[#5b21b6] bg-indigo-50/40 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                <div className="flex items-center gap-3.5">
                  <div className="w-11 h-11 rounded-lg bg-indigo-100 text-[#4c1d95] flex items-center justify-center font-extrabold text-xs">
                    PLC
                  </div>
                  <div>
                    <div className="text-sm font-bold text-slate-900">Generate .PLC File</div>
                    <div className="text-xs text-slate-500">For AERMOD Input</div>
                  </div>
                </div>
                <span
                  className={`w-5 h-5 rounded-full border-2 flex items-center justify-center ${
                    mode === 'plc' || mode === 'both' ? 'border-[#5b21b6]' : 'border-slate-300'
                  }`}
                >
                  {(mode === 'plc' || mode === 'both') && (
                    <span className="w-2.5 h-2.5 rounded-full bg-[#5b21b6]" />
                  )}
                </span>
              </button>
            </div>
          </section>

          {/* Convert Now CTA */}
          <div className="pt-1 flex justify-center">
            <button
              type="button"
              onClick={handleConvert}
              disabled={!report || isRunning}
              className="inline-flex items-center gap-2.5 px-8 py-3 rounded-xl bg-gradient-to-r from-[#4c1d95] to-[#6d28d9] text-white text-sm font-bold shadow-md shadow-indigo-500/20 hover:opacity-95 disabled:opacity-40 transition-opacity"
            >
              {isRunning ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Settings className="w-4 h-4" />
              )}
              <span>{isRunning ? 'Converting...' : 'Convert Now'}</span>
              {!isRunning && <ArrowRight className="w-4 h-4" />}
            </button>
          </div>

          {error && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Output & Downloads */}
          {job && (
            <div className="pt-4 border-t border-slate-200 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold text-slate-700">
                  Conversion Status {job.stage ? `— ${job.stage}` : ''}
                </div>
                <StatusBadge status={result?.status || job.status} />
              </div>

              {job.error && (
                <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
                  {job.error}
                </div>
              )}

              {result && (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <div className="text-slate-500">Observations</div>
                      <div className="font-bold text-slate-900 mt-0.5">{result.observation_count}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <div className="text-slate-500">Missing Values</div>
                      <div className="font-bold text-slate-900 mt-0.5">{result.missing_value_count}</div>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <div className="text-slate-500 mb-1">EPA AERMET</div>
                      <StatusBadge status={result.aermet?.status} />
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <div className="text-slate-500 mb-1">Verifier</div>
                      <StatusBadge status={result.status} />
                    </div>
                  </div>

                  {result.verification?.comparisons?.some((c) => !c.passed) && (
                    <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1.5">
                      <div className="font-semibold">Verification Failure Reasoning</div>
                      {result.verification.comparisons
                        .filter((c) => !c.passed)
                        .map((c) => {
                          const failedFields = Object.entries(c.numeric?.fields || {})
                            .filter(([, v]) => !v.passed)
                            .map(([k, v]) => `${k} (${v.accuracy_pct?.toFixed(1)}% match, ${v.mismatch_count} mismatches)`)
                          return (
                            <div key={c.file_type} className="text-amber-800">
                              <span className="font-semibold">{c.file_type}:</span>{' '}
                              {!c.structural?.passed && 'Structural mismatch (row/column count). '}
                              {failedFields.length > 0
                                ? `Numeric tolerance exceeded on: ${failedFields.join(', ')}.`
                                : 'Comparison did not pass.'}
                            </div>
                          )
                        })}
                    </div>
                  )}

                  {result.downloads?.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {result.downloads.map((f) => (
                        <a
                          key={f.file_id}
                          href={getDownloadUrl(f.file_id)}
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#1a1540] text-white text-xs font-semibold hover:bg-[#2e236c]"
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
          )}
        </div>
      </main>
    </div>
  )
}
