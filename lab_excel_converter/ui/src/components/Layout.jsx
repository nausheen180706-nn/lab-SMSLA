import React, { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  LayoutDashboard,
  Upload,
  BarChart3,
  RefreshCw,
  CloudSun,
  Mountain,
  Wind,
  CheckCircle2,
  FolderDown,
  History,
  Settings,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
} from 'lucide-react'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/upload', label: 'Upload Report', icon: Upload },
  { to: '/analysis', label: 'Data Analysis', icon: BarChart3 },
  { to: '/conversion', label: 'File Conversion', icon: RefreshCw },
  { to: '/aermet', label: 'AERMET Processing', icon: CloudSun },
  { to: '/aermap', label: 'AERMAP Processing', icon: Mountain },
  { to: '/aermod', label: 'AERMOD Modelling', icon: Wind },
  { to: '/verification', label: 'Output Verification', icon: CheckCircle2 },
  { to: '/files', label: 'Generated Files', icon: FolderDown },
  { to: '/history', label: 'Processing History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Layout({ children, activeReport }) {
  const [collapsed, setCollapsed] = useState(false)
  const location = useLocation()

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <aside
        className={`${
          collapsed ? 'w-20' : 'w-64'
        } bg-navy-900 text-slate-100 flex flex-col transition-all duration-200 shrink-0 border-r border-slate-800`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-lg bg-emerald-600 flex items-center justify-center shrink-0 shadow-sm">
              <FlaskConical className="w-5 h-5 text-white" />
            </div>
            {!collapsed && (
              <div className="leading-tight">
                <div className="font-bold tracking-wide text-sm text-white">SMSLA</div>
                <div className="text-[11px] text-slate-400 truncate">Environmental Intelligence</div>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((v) => !v)}
            className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-navy-800"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 py-4 px-2.5 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-navy-800 hover:text-white'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        {!collapsed && (
          <div className="p-3 m-2.5 rounded-lg bg-navy-800 border border-slate-700/60 text-xs">
            <div className="text-slate-400 uppercase tracking-wider text-[10px] font-semibold mb-1">
              Active Report
            </div>
            <div className="text-slate-100 font-medium truncate">
              {activeReport?.file_name || 'No report selected'}
            </div>
          </div>
        )}
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-6 flex items-center justify-between shrink-0">
          <div>
            <h1 className="text-base font-semibold text-slate-900">
              SMSLA — Environmental Intelligence &amp; Report Conversion System
            </h1>
            <p className="text-xs text-slate-500">
              AERMET · AERMAP · AERMOD · ML Converter · Automated Verifier
            </p>
          </div>
          {activeReport && (
            <div className="hidden sm:flex items-center gap-2 text-xs bg-emerald-50 text-emerald-800 border border-emerald-200 px-3 py-1.5 rounded-full font-medium">
              <span>Active:</span>
              <span className="font-semibold">{activeReport.file_name}</span>
              <span className="text-emerald-600">({activeReport.row_count} rows)</span>
            </div>
          )}
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
            >
              {children}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
    </div>
  )
}
