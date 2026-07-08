import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  Archive,
  ArrowRight,
  CheckCircle2,
  FolderInput,
  Images,
  Play,
  RefreshCw,
  ScanFace,
  Users,
} from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { api, eventUrl, Job } from '../api'

const terminalStatuses = new Set(['completed', 'failed', 'cancelled'])

export default function ProjectPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const [notice, setNotice] = useState('')
  const [liveJob, setLiveJob] = useState<Job | null>(null)

  const { data: project, isLoading } = useQuery({
    queryKey: ['project', id],
    queryFn: () => api.project(id),
  })
  const { data: jobs = [] } = useQuery({
    queryKey: ['jobs', id],
    queryFn: () => api.jobs(id),
  })
  const current = liveJob || jobs[0]

  useEffect(() => {
    if (!liveJob && jobs[0]) setLiveJob(jobs[0])
  }, [jobs, liveJob])

  useEffect(() => {
    if (!current || terminalStatuses.has(current.status)) return
    const stream = new EventSource(eventUrl(`/api/jobs/${current.id}/events`))
    stream.onmessage = event => {
      const update = JSON.parse(event.data) as Job
      setLiveJob(update)
      if (terminalStatuses.has(update.status)) {
        stream.close()
        if (update.kind === 'import' && update.status === 'completed') {
          setNotice(update.message || 'Import complete')
        }
        if (update.kind === 'export' && update.status === 'completed') {
          setNotice(update.message || 'Export complete')
        }
        qc.invalidateQueries({ queryKey: ['project', id] })
        qc.invalidateQueries({ queryKey: ['jobs', id] })
        qc.invalidateQueries({ queryKey: ['clusters', id] })
      }
    }
    return () => stream.close()
  }, [current?.id, current?.status, id, qc])

  const importer = useMutation({
    mutationFn: () => api.importPhotos(id),
    onSuccess: job => {
      setLiveJob(job)
      qc.invalidateQueries({ queryKey: ['jobs', id] })
    },
  })
  const processor = useMutation({
    mutationFn: () => api.process(id),
    onSuccess: job => {
      setLiveJob(job)
      qc.invalidateQueries({ queryKey: ['jobs', id] })
    },
  })
  const exporter = useMutation({
    mutationFn: (crops: boolean) => api.export(id, crops),
    onSuccess: job => {
      setLiveJob(job)
      qc.invalidateQueries({ queryKey: ['jobs', id] })
    },
  })

  const progressLabel = useMemo(() => {
    if (!current) return ''
    if (current.kind === 'import') return current.status === 'completed' ? 'IMPORT COMPLETE' : 'IMPORTING PHOTOS'
    if (current.kind === 'export') return current.status === 'completed' ? 'EXPORT COMPLETE' : 'EXPORTING FOLDERS'
    if (current.progress < .75) return 'DETECTING FACES'
    if (current.progress < 1) return 'GROUPING PEOPLE'
    return 'PROCESSING COMPLETE'
  }, [current])

  if (isLoading || !project) return <div className="loading">Opening project…</div>
  const canReview = project.total_clusters > 0
  const processing = current && ['queued', 'running'].includes(current.status)
  const importing = processing && current?.kind === 'import'
  const exporting = processing && current?.kind === 'export'
  const detecting = processing && current?.kind === 'processing'
  const visibleError = current?.status === 'failed' ? current.message : null

  return <div className="page">
    <header className="project-head">
      <div>
        <span className="eyebrow">EVENT / {project.status.toUpperCase()}</span>
        <h1>{project.name}</h1>
        <p>{project.event_date}{project.location && ` · ${project.location}`}</p>
      </div>
      {canReview && <Link className="primary" to={`/projects/${project.id}/review`}>Review people <ArrowRight /></Link>}
    </header>

    {notice && <div className="notice"><CheckCircle2 />{notice}</div>}
    {processing && <section className="progress-band">
      <div><span>{progressLabel}</span><strong>{current.message}</strong></div>
      <b>{Math.round(current.progress * 100)}%</b>
      <div className="progress-track"><i style={{ width: `${current.progress * 100}%` }} /></div>
    </section>}
    {visibleError && <div className="warning"><AlertTriangle /><div><strong>Processing needs attention</strong><p>{visibleError}</p></div></div>}

    <section className="metrics">
      <Metric icon={<Images />} value={project.total_photos} label="Photos imported" />
      <Metric icon={<ScanFace />} value={project.total_faces} label="Faces detected" />
      <Metric icon={<Users />} value={project.total_clusters} label="Reviewable people" />
      <Metric icon={<CheckCircle2 />} value={project.named_people} label="Named people" />
      <Metric icon={<AlertTriangle />} value={project.ambiguous_people} label="Single-face / attention" />
      <Metric icon={<Images />} value={project.low_quality_faces} label="Ignored low quality" />
    </section>

    <section className="workflow">
      <div className="section-title"><span>WORKFLOW</span><h2>Next actions</h2></div>
      <Action n="01" icon={<FolderInput />} title="Import photos" detail={project.input_folder} action={importer.isPending || importing ? 'Importing…' : 'Scan folder'} onClick={() => importer.mutate()} disabled={importer.isPending || !!importing} />
      <Action n="02" icon={<Play />} title="Detect and group people" detail="Runs privately on this computer. Processing can be resumed." action={detecting ? 'Processing…' : project.total_faces ? 'Resume processing' : 'Start processing'} onClick={() => processor.mutate()} disabled={processor.isPending || !!processing} />
      <Action n="03" icon={<ScanFace />} title="Review people" detail={`${project.total_clusters} groups · ${project.unknown_people} still unknown`} action="Open review" href={`/projects/${project.id}/review`} disabled={!canReview} />
      <Action n="04" icon={<RefreshCw />} title="Export folders" detail="Versioned export with originals and reports." action={exporter.isPending || exporting ? 'Exporting…' : 'Export now'} onClick={() => exporter.mutate(false)} disabled={!canReview || exporter.isPending || !!exporting} />
    </section>

    <section className="project-details">
      <div><span>INPUT FOLDER</span><code>{project.input_folder}</code></div>
      <div><span>OUTPUT FOLDER</span><code>{project.output_folder}</code></div>
      <button className="ghost danger" onClick={() => api.archive(project.id).then(() => location.href = '/')}><Archive />Archive project</button>
    </section>
  </div>
}

function Metric({ icon, value, label }: { icon: React.ReactNode; value: number; label: string }) {
  return <div>{icon}<strong>{value.toLocaleString()}</strong><span>{label}</span></div>
}

function Action({ n, icon, title, detail, action, onClick, href, disabled }: { n: string; icon: React.ReactNode; title: string; detail: string; action: string; onClick?: () => void; href?: string; disabled?: boolean }) {
  return <div className={`action-row ${disabled ? 'disabled' : ''}`}>
    <span>{n}</span><i>{icon}</i><div><strong>{title}</strong><small>{detail}</small></div>
    {href && !disabled ? <Link to={href}>{action}<ArrowRight /></Link> : <button onClick={onClick} disabled={disabled}>{action}<ArrowRight /></button>}
  </div>
}
