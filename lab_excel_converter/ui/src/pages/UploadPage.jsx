import React, { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { UploadCloud, FileCheck2, FolderOpen, AlertCircle } from 'lucide-react'
import { uploadReport, analyzePath } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function UploadPage({ activeReport, setActiveReport }) {
  const [filePath, setFilePath] = useState('')
  const [progress, setProgress] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const onDrop = useCallback(
    async (acceptedFiles) => {
      if (!acceptedFiles?.length) return
      setError('')
      setLoading(true)
      setProgress(0)
      try {
        const res = await uploadReport(acceptedFiles[0], setProgress)
        setActiveReport(res)
      } catch (err) {
        setError(err?.response?.data?.detail || err.message || 'Upload failed')
      } finally {
        setLoading(false)
      }
    },
    [setActiveReport]
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
      'text/csv': ['.csv'],
    },
  })

  const handleAnalyzePath = async (e) => {
    e.preventDefault()
    if (!filePath.trim()) return
    setError('')
    setLoading(true)
    try {
      const res = await analyzePath(filePath.trim())
      setActiveReport(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Failed to analyze file path')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div
          {...getRootProps()}
          className={`bg-white rounded-xl border-2 border-dashed p-8 text-center cursor-pointer transition-colors ${
            isDragActive ? 'border-emerald-600 bg-emerald-50/40' : 'border-slate-300 hover:border-emerald-500'
          }`}
        >
          <input {...getInputProps()} />
          <UploadCloud className="w-10 h-10 text-emerald-600 mx-auto mb-3" />
          <p className="text-sm font-semibold text-slate-800">
            Drag &amp; drop an Excel/CSV weather report here, or click to browse
          </p>
          <p className="text-xs text-slate-500 mt-1">Supported formats: .xlsx, .xls, .csv</p>
          {loading && progress > 0 && (
            <div className="mt-4 w-full bg-slate-200 rounded-full h-2 overflow-hidden">
              <div className="bg-emerald-600 h-2 transition-all" style={{ width: `${progress}%` }} />
            </div>
          )}
        </div>

        <form onSubmit={handleAnalyzePath} className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-800 mb-2">
              <FolderOpen className="w-4 h-4 text-emerald-600" />
              <span>Or Analyze Local File Path</span>
            </div>
            <p className="text-xs text-slate-500 mb-3">
              Enter an absolute Windows path to an existing Excel or CSV meteorological report.
            </p>
            <input
              type="text"
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="C:\Users\DINESH\Downloads\weather_station_report.xlsx"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !filePath.trim()}
            className="mt-4 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 disabled:opacity-50"
          >
            {loading ? 'Analyzing...' : 'Validate & Preview Path'}
          </button>
        </form>
      </div>

      {error && (
        <div className="p-4 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {activeReport && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <FileCheck2 className="w-5 h-5 text-emerald-600" />
              <h2 className="text-sm font-semibold text-slate-900">{activeReport.file_name}</h2>
              <StatusBadge status={activeReport.is_valid ? 'PASS' : 'FAIL'} />
            </div>
            <div className="text-xs text-slate-500">
              {(activeReport.file_size_bytes / 1024).toFixed(1)} KB · {activeReport.row_count} rows · {activeReport.column_count} cols
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Detected Parameters</div>
              <div className="font-semibold text-slate-900 mt-1">{activeReport.detected_parameters?.length || 0}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Missing Values</div>
              <div className="font-semibold text-slate-900 mt-1">{activeReport.missing_value_count}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Duplicate Timestamps</div>
              <div className="font-semibold text-slate-900 mt-1">{activeReport.duplicate_timestamp_count}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">ML Anomalies</div>
              <div className="font-semibold text-slate-900 mt-1">{activeReport.anomaly_count}</div>
            </div>
          </div>

          {activeReport.preview_rows?.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-slate-600">
                    {Object.keys(activeReport.preview_rows[0]).slice(0, 10).map((col) => (
                      <th key={col} className="p-2 border border-slate-200 font-semibold">{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {activeReport.preview_rows.slice(0, 8).map((row, i) => (
                    <tr key={i} className="hover:bg-slate-50">
                      {Object.keys(activeReport.preview_rows[0]).slice(0, 10).map((col) => (
                        <td key={col} className="p-2 border border-slate-200 text-slate-700">{row[col]}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
