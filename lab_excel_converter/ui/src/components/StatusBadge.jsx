import React from 'react'

const STYLES = {
  PASS: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  SUCCESS: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  COMPLETED: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  'PARTIAL PASS': 'bg-amber-100 text-amber-800 border-amber-200',
  INSUFFICIENT_DATA: 'bg-amber-100 text-amber-800 border-amber-200',
  RUNNING: 'bg-sky-100 text-sky-800 border-sky-200',
  QUEUED: 'bg-sky-100 text-sky-800 border-sky-200',
  FAIL: 'bg-rose-100 text-rose-800 border-rose-200',
  FAILED: 'bg-rose-100 text-rose-800 border-rose-200',
  BLOCKED: 'bg-rose-100 text-rose-800 border-rose-200',
  'NOT VERIFIED': 'bg-slate-100 text-slate-700 border-slate-200',
  'NOT CONFIGURED': 'bg-slate-100 text-slate-600 border-slate-200',
  'WAITING FOR INPUT': 'bg-amber-100 text-amber-800 border-amber-200',
  READY: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  SKIPPED: 'bg-slate-100 text-slate-600 border-slate-200',
  NOT_RUN: 'bg-slate-100 text-slate-600 border-slate-200',
}

export default function StatusBadge({ status }) {
  const key = String(status || 'NOT VERIFIED').toUpperCase()
  const cls = STYLES[key] || 'bg-slate-100 text-slate-700 border-slate-200'
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      {key}
    </span>
  )
}
