import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Archive, ChevronRight, Folder, LayoutGrid, Plus, Settings, Users, X } from 'lucide-react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import Dashboard from './pages/Dashboard'
import ProjectPage from './pages/ProjectPage'
import ReviewPage from './pages/ReviewPage'
import KnownPeople from './pages/KnownPeople'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  const location = useLocation()
  const [create, setCreate] = useState(false)
  const { data: projects = [] } = useQuery({ queryKey: ['projects'], queryFn: () => api.projects() })

  return <div className="shell">
    <aside>
      <Link to="/" className="brand"><span>B</span><div>BroSnap<small>EVENT PHOTO SORTER</small></div></Link>
      <nav>
        <NavLink to="/"><LayoutGrid />Projects</NavLink>
        <NavLink to="/known"><Users />Known people</NavLink>
        <NavLink to="/archived"><Archive />Archive</NavLink>
      </nav>
      <div className="side-label">RECENT PROJECTS</div>
      <div className="recent">{projects.slice(0, 5).map(project =>
        <Link key={project.id} to={`/projects/${project.id}`}>
          <i className={`dot ${project.status === 'Exported' ? 'done' : ''}`} />
          <span>{project.name}</span><ChevronRight />
        </Link>
      )}</div>
      <button className="side-new" onClick={() => setCreate(true)}><Plus />New project</button>
      <div className="side-bottom"><Link to="/settings"><Settings />Settings</Link><small>Private · Local only</small></div>
    </aside>

    <main><AnimatePresence mode="wait"><motion.div key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: .18 }} className="route">
      <Routes location={location}>
        <Route path="/" element={<Dashboard onCreate={() => setCreate(true)} />} />
        <Route path="/archived" element={<Dashboard archived onCreate={() => setCreate(true)} />} />
        <Route path="/projects/:id" element={<ProjectPage />} />
        <Route path="/projects/:id/review" element={<ReviewPage />} />
        <Route path="/known" element={<KnownPeople />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<div className="empty"><h2>Nothing here yet.</h2><Link to="/">Return to projects</Link></div>} />
      </Routes>
    </motion.div></AnimatePresence></main>
    {create && <CreateProject onClose={() => setCreate(false)} />}
  </div>
}

function CreateProject({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState({
    name: '', event_date: new Date().toISOString().slice(0, 10), location: '',
    event_type: '', input_folder: '', output_folder: '', notes: '', recursive: true,
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [selecting, setSelecting] = useState<'input_folder' | 'output_folder' | null>(null)

  const chooseFolder = async (field: 'input_folder' | 'output_folder') => {
    setSelecting(field)
    setError('')
    try {
      const result = await api.pickFolder(field === 'input_folder' ? 'input' : 'output')
      if (result.path) setForm(current => ({ ...current, [field]: result.path }))
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setSelecting(null)
    }
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.input_folder || !form.output_folder) {
      setError('Choose both an input and output folder.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.createProject(form)
      location.href = '/'
    } catch (reason) {
      setError((reason as Error).message)
      setBusy(false)
    }
  }

  return <div className="modal-backdrop"><motion.form className="modal" onSubmit={submit} initial={{ opacity: 0, scale: .97, y: 12 }} animate={{ opacity: 1, scale: 1, y: 0 }}>
    <header><div><small>NEW EVENT</small><h2>Create project</h2></div><button type="button" className="icon" onClick={onClose}><X /></button></header>
    <label>Project name<input required value={form.name} onChange={event => setForm({ ...form, name: event.target.value })} placeholder="Brototype 2.0 Meetup" /></label>
    <div className="form-row">
      <label>Event date<input required type="date" value={form.event_date} onChange={event => setForm({ ...form, event_date: event.target.value })} /></label>
      <label>Location<input value={form.location} onChange={event => setForm({ ...form, location: event.target.value })} placeholder="Kochi" /></label>
    </div>
    <FolderField label="Input photo folder" value={form.input_folder} placeholder="Choose the folder containing event photos" loading={selecting === 'input_folder'} onChoose={() => chooseFolder('input_folder')} hint="Original files stay untouched. External drives are supported." />
    <FolderField label="Output folder" value={form.output_folder} placeholder="Choose where exported folders will be saved" loading={selecting === 'output_folder'} onChoose={() => chooseFolder('output_folder')} />
    <label>Notes<textarea value={form.notes} onChange={event => setForm({ ...form, notes: event.target.value })} placeholder="Optional event notes" /></label>
    {error && <p className="error">{error}</p>}
    <footer><button type="button" className="ghost" onClick={onClose}>Cancel</button><button className="primary" disabled={busy || !!selecting}>{busy ? 'Creating…' : 'Create project'}</button></footer>
  </motion.form></div>
}

function FolderField({ label, value, placeholder, hint, loading, onChoose }: { label: string; value: string; placeholder: string; hint?: string; loading: boolean; onChoose: () => void }) {
  return <label>{label}
    <button type="button" className={`folder-field ${value ? 'selected' : ''}`} onClick={onChoose} disabled={loading}>
      <Folder /><span>{loading ? 'Opening system folder picker…' : value || placeholder}</span><strong>{loading ? 'Opening…' : value ? 'Change' : 'Choose'}</strong>
    </button>
    {hint && <small>{hint}</small>}
  </label>
}
