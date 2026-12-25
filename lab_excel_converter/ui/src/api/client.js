import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || ''

export const api = axios.create({
  baseURL,
  timeout: 180000,
})

export function getDownloadUrl(fileId) {
  return `${baseURL}/api/download/${fileId}`
}

export async function fetchHealth() {
  const { data } = await api.get('/api/health')
  return data
}

export async function fetchSystemStatus() {
  const { data } = await api.get('/api/system/status')
  return data
}

export async function fetchHistory() {
  const { data } = await api.get('/api/history')
  return data
}

export async function fetchFiles() {
  const { data } = await api.get('/api/files')
  return data.files || []
}

export async function uploadReport(file, onProgress) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post('/api/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (evt) => {
      if (onProgress && evt.total) {
        onProgress(Math.round((evt.loaded * 100) / evt.total))
      }
    },
  })
  return data
}

export async function analyzePath(filePath) {
  const { data } = await api.post('/api/analyze-path', { file_path: filePath })
  return data
}

export async function fetchAnalysis(jobId) {
  const { data } = await api.get(`/api/analysis/${encodeURIComponent(jobId)}`)
  return data
}

export async function startConversion(payload) {
  const { data } = await api.post('/api/conversion/start', payload)
  return data
}

export async function fetchConversionStatus(jobId) {
  const { data } = await api.get(`/api/conversion/status/${encodeURIComponent(jobId)}`)
  return data
}

export async function validateAermet(payload) {
  const { data } = await api.post('/api/aermet/validate', payload)
  return data
}

export async function runAermet(payload) {
  const { data } = await api.post('/api/aermet/run', payload)
  return data
}

export async function validateAermod(payload) {
  const { data } = await api.post('/api/aermod/validate', payload)
  return data
}

export async function fetchAermapStatus() {
  const { data } = await api.get('/api/aermap/status')
  return data
}

export async function fetchDemInfo(demPath = '') {
  const params = demPath ? { dem_path: demPath } : {}
  const { data } = await api.get('/api/aermap/dem-info', { params })
  return data
}

export async function validateAermap(payload) {
  const { data } = await api.post('/api/aermap/validate', payload)
  return data
}

export async function previewAermap(payload) {
  const { data } = await api.post('/api/aermap/preview', payload)
  return data
}

export async function runAermap(payload) {
  const { data } = await api.post('/api/aermap/run', payload)
  return data
}

export async function previewAermod(payload) {
  const { data } = await api.post('/api/aermod/preview', payload)
  return data
}

export async function runAermod(payload) {
  const { data } = await api.post('/api/aermod/run', payload)
  return data
}

export async function runVerification() {
  const { data } = await api.post('/api/verification/run')
  return data
}

export async function fetchVerificationReport(jobId = 'latest') {
  const { data } = await api.get(`/api/verification/report/${encodeURIComponent(jobId)}`)
  return data
}
