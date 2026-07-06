import { useEffect, useState } from 'react'
import { AlertTriangle, LoaderCircle, RefreshCw } from 'lucide-react'
import { api, configureApi } from './api'

type Connection = { base_url: string; token: string }
type State = { status: 'loading' | 'ready' | 'error'; message?: string }

const isTauri = () => '__TAURI_INTERNALS__' in window

async function connect(): Promise<Connection> {
  if (!isTauri()) return { base_url: '', token: '' }
  const { invoke } = await import('@tauri-apps/api/core')
  const deadline = Date.now() + 60_000
  let lastError = 'Backend has not reported ready.'
  while (Date.now() < deadline) {
    try {
      return await invoke<Connection>('backend_connection')
    } catch (reason) {
      lastError = String(reason)
      await new Promise(resolve => setTimeout(resolve, 250))
    }
  }
  throw new Error(lastError)
}

export default function BackendGate({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<State>({ status: 'loading' })
  const start = async (restart = false) => {
    setState({ status: 'loading' })
    try {
      if (restart && isTauri()) {
        const { invoke } = await import('@tauri-apps/api/core')
        await invoke('restart_backend')
      }
      const connection = await connect()
      configureApi(connection.base_url, connection.token)
      if (isTauri()) {
        const model = await api.model()
        if (!model.ready) {
          const missing = model.provisioning?.missing?.join(', ')
          const provisioningError = model.provisioning?.error ? ` Download error: ${model.provisioning.error}.` : ''
          throw new Error(`${model.error || 'The buffalo_l model is unavailable.'}${missing ? ` Missing: ${missing}.` : ''}${provisioningError} Check your internet connection and retry, or reinstall BroSnap.`)
        }
      }
      setState({ status: 'ready' })
    } catch (reason) {
      setState({ status: 'error', message: reason instanceof Error ? reason.message : String(reason) })
    }
  }
  useEffect(() => { void start() }, [])
  if (state.status === 'ready') return children
  return <main className="backend-gate">
    <div className="backend-gate-mark">B</div>
    {state.status === 'loading' ? <><LoaderCircle className="spin"/><h1>Starting BroSnap</h1><p>Preparing your private photo workspace…</p></> : <><AlertTriangle/><h1>BroSnap could not start</h1><p>{state.message || 'The local processing service is unavailable.'}</p><button className="primary" onClick={() => void start(true)}><RefreshCw/>Try again</button><small>If this continues, check %LOCALAPPDATA%\BroSnap\logs\brosnap.log.</small></>}
  </main>
}
