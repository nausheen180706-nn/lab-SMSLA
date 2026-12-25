import React, { useEffect, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { fetchFiles, getDownloadUrl } from '../api/client'

export default function FilesPage() {
  const [files, setFiles] = useState([])
  const [filter, setFilter] = useState('all')
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    fetchFiles().then(setFiles).finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [])

  const visible = filter === 'all' ? files : files.filter((f) => f.category === filter)

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {['all', 'sfc', 'plc', 'aermap', 'aermod', 'report', 'input'].map((cat) => (
            <button
              key={cat}
              onClick={() => setFilter(cat)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold uppercase ${
                filter === cat ? 'bg-navy-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
        <button onClick={load} className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
        {visible.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-400">No files found in this category.</div>
        ) : (
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Filename</th>
                <th className="py-2 pr-4">Category</th>
                <th className="py-2 pr-4">Extension</th>
                <th className="py-2 pr-4">Size</th>
                <th className="py-2 pr-4">Modified (UTC)</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((f) => (
                <tr key={f.file_id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-4 font-medium text-slate-800">{f.name}</td>
                  <td className="py-2.5 pr-4 uppercase text-xs text-slate-500">{f.category}</td>
                  <td className="py-2.5 pr-4 font-mono text-xs">{f.extension}</td>
                  <td className="py-2.5 pr-4 text-slate-600">{(f.size_bytes / 1024).toFixed(1)} KB</td>
                  <td className="py-2.5 pr-4 text-xs text-slate-500">{f.modified_at?.slice(0, 19).replace('T', ' ')}</td>
                  <td className="py-2.5">
                    <a
                      href={getDownloadUrl(f.file_id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                    >
                      <Download className="w-3 h-3" /> Download
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
