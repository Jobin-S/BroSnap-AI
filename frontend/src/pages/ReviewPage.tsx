import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertCircle, ArrowLeft, Check, ChevronLeft, ChevronRight, Image, Merge,
  RefreshCw, RotateCcw, Save, Search, Sparkles, UserPlus, X,
} from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { api, Cluster, Face, mediaUrl } from '../api'

const categories = ['Staff', 'Student', 'Guest', 'Speaker', 'Other']
type Queue = 'confident' | 'attention' | 'unknown' | 'reviewed' | 'low'
type MergeState = { sourceId: string; targetId?: string }

const sortPeopleAlphabetically = (left: Cluster, right: Cluster) => {
  const nameOrder = (left.display_name || left.code).localeCompare(right.display_name || right.code, undefined, { sensitivity: 'base' })
  return nameOrder || left.code.localeCompare(right.code, undefined, { sensitivity: 'base' })
}

export default function ReviewPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const [queue, setQueue] = useState<Queue>('confident')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState('')
  const [selectedFaces, setSelectedFaces] = useState<string[]>([])
  const [mergeState, setMergeState] = useState<MergeState | null>(null)
  const [name, setName] = useState('')
  const [category, setCategory] = useState('Staff')

  const { data: project } = useQuery({ queryKey: ['project', id], queryFn: () => api.project(id) })
  const { data: clusters = [], isLoading } = useQuery({ queryKey: ['clusters', id], queryFn: () => api.clusters(id) })
  const { data: lowFaces = [] } = useQuery({ queryKey: ['low-quality', id], queryFn: () => api.lowQualityFaces(id), enabled: queue === 'low' })

  const counts = useMemo(() => ({
    confident: clusters.filter(cluster => cluster.review_queue === 'confident').length,
    attention: clusters.filter(cluster => cluster.review_queue === 'attention').length,
    unknown: clusters.filter(cluster => cluster.review_queue === 'unknown').length,
    reviewed: clusters.filter(cluster => cluster.review_queue === 'reviewed').length,
  }), [clusters])

  const visible = useMemo(() => clusters
    .filter(cluster => queue !== 'low' && cluster.review_queue === queue)
    .filter(cluster => `${cluster.display_name || ''} ${cluster.code}`.toLowerCase().includes(search.toLowerCase()))
    .sort((left, right) => right.review_priority - left.review_priority), [clusters, queue, search])

  useEffect(() => {
    if (queue === 'low') return
    if (!visible.some(cluster => cluster.id === selected)) setSelected(visible[0]?.id || '')
  }, [visible, selected, queue])

  const current = clusters.find(cluster => cluster.id === selected)
  const position = visible.findIndex(cluster => cluster.id === selected)
  const { data: faces = [] } = useQuery({ queryKey: ['faces', selected], queryFn: () => api.faces(selected), enabled: !!selected && queue !== 'low' })
  const { data: similar = [] } = useQuery({ queryKey: ['similar', selected], queryFn: () => api.similarClusters(selected), enabled: !!selected && queue !== 'low' })

  useEffect(() => {
    setName(current?.display_name || '')
    setCategory(current?.category || 'Staff')
    setSelectedFaces([])
  }, [current?.id])

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['clusters', id] })
    qc.invalidateQueries({ queryKey: ['project', id] })
    qc.invalidateQueries({ queryKey: ['faces', selected] })
  }
  const nextId = () => visible[position + 1]?.id || visible[position - 1]?.id || ''

  const save = useMutation({
    mutationFn: async () => {
      const saved = await api.updateCluster(selected, { display_name: name.trim() || null, category, status: name.trim() ? 'named' : 'unreviewed' })
      if (name.trim()) await api.saveKnown(selected)
      return saved
    },
    onSuccess: () => {
      setSelected(nextId())
      invalidate()
      qc.invalidateQueries({ queryKey: ['known'] })
    },
  })
  const markUnknown = useMutation({
    mutationFn: () => api.updateCluster(selected, { display_name: null, category, status: 'unknown' }),
    onSuccess: () => { setSelected(nextId()); invalidate() },
  })
  const move = useMutation({ mutationFn: (status: string) => api.move(id, selectedFaces, undefined, status), onSuccess: () => { setSelectedFaces([]); invalidate() } })
  const known = useMutation({ mutationFn: () => api.saveKnown(selected), onSuccess: () => qc.invalidateQueries({ queryKey: ['known'] }) })
  const undo = useMutation({ mutationFn: () => api.undo(id), onSuccess: invalidate })
  const rebuild = useMutation({ mutationFn: () => api.rebuildClusters(id), onSuccess: invalidate })

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const tag = (event.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return
      if (event.key === 'ArrowRight' && position < visible.length - 1) setSelected(visible[position + 1].id)
      if (event.key === 'ArrowLeft' && position > 0) setSelected(visible[position - 1].id)
      if (event.key.toLowerCase() === 'u' && current) markUnknown.mutate()
      if (event.key.toLowerCase() === 'm' && current) setMergeState({ sourceId: current.id })
      if ((event.metaKey || event.ctrlKey) && event.key === 'Enter' && current) save.mutate()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [position, visible, current?.id, name, category])

  const reviewed = counts.reviewed
  const reviewable = clusters.filter(cluster => cluster.review_queue !== 'unknown').length

  return <div className="review-shell">
    <header className="review-top">
      <Link to={`/projects/${id}`}><ArrowLeft /></Link>
      <div><strong>{project?.name}</strong><span>High-confidence review</span></div>
      <div className="review-progress"><span>{reviewed} of {reviewable} people reviewed</span><i><b style={{ width: `${reviewable ? reviewed / reviewable * 100 : 0}%` }} /></i></div>
      <button className="ghost" onClick={() => undo.mutate()}><RotateCcw />Undo</button>
    </header>

    <aside className="cluster-rail">
      <div className="rail-tools">
        <div className="search"><Search /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Find a person" /></div>
        <div className="queue-tabs">
          <QueueButton active={queue === 'confident'} label="Confident" count={counts.confident} onClick={() => setQueue('confident')} />
          <QueueButton active={queue === 'attention'} label="Needs attention" count={counts.attention} onClick={() => setQueue('attention')} />
          <QueueButton active={queue === 'unknown'} label="Unknown" count={counts.unknown} onClick={() => setQueue('unknown')} />
          <QueueButton active={queue === 'reviewed'} label="Reviewed" count={counts.reviewed} onClick={() => setQueue('reviewed')} />
          <QueueButton active={queue === 'low'} label="Low quality" count={project?.low_quality_faces || 0} onClick={() => setQueue('low')} />
        </div>
        <button className="rebuild-button" onClick={() => rebuild.mutate()} disabled={rebuild.isPending}><RefreshCw />{rebuild.isPending ? 'Improving groups…' : 'Improve unreviewed groups'}</button>
      </div>
      <div className="cluster-list">
        {isLoading && <p className="rail-message">Loading people…</p>}
        {visible.map(cluster => <button key={cluster.id} className={cluster.id === selected ? 'active' : ''} onClick={() => setSelected(cluster.id)}>
          {cluster.representative_url ? <img src={mediaUrl(cluster.representative_url)} /> : <div />}
          <span><strong>{cluster.display_name || cluster.code}</strong><small>{cluster.face_count} clear faces · {cluster.photo_count} photos</small></span>
          {cluster.review_queue === 'confident' ? <Sparkles /> : cluster.status === 'named' ? <Check /> : null}
        </button>)}
        {!isLoading && queue !== 'low' && !visible.length && <p className="rail-message">No people in this queue.</p>}
      </div>
    </aside>

    {queue === 'low'
      ? <LowQualityTray projectId={id} faces={lowFaces} clusters={clusters} refresh={() => { qc.invalidateQueries({ queryKey: ['low-quality', id] }); invalidate() }} />
      : current
        ? <>
          <ReviewCanvas cluster={current} faces={faces} selectedFaces={selectedFaces} setSelectedFaces={setSelectedFaces} />
          <aside className="inspector">
            <div className="inspector-count">{String(position + 1).padStart(2, '0')} <span>/ {String(visible.length).padStart(2, '0')}</span></div>
            <div className={`confidence-note ${current.review_queue}`}>
              <small>{Math.round(current.review_confidence * 100)}% REVIEW CONFIDENCE</small>
              <strong>{current.face_count} clear faces across {current.photo_count} photos</strong>
              {current.ambiguity_reason && <span>{current.ambiguity_reason}</span>}
            </div>
            <div>
              <label>PERSON NAME<input value={name} onChange={event => setName(event.target.value)} placeholder="Enter a name" /></label>
              <label>CATEGORY<select value={category} onChange={event => setCategory(event.target.value)}>{categories.map(value => <option key={value}>{value}</option>)}</select></label>
            </div>
            <div className="inspector-actions">
              <button className="primary" onClick={() => save.mutate()} disabled={save.isPending}><Save />{save.isPending ? 'Saving person…' : 'Save, remember & next'} <kbd>⌘↵</kbd></button>
              <button className="ghost" disabled={!current.display_name} onClick={() => known.mutate()}><UserPlus />Refresh known-person reference</button>
              <button className="ghost" onClick={() => setMergeState({ sourceId: current.id })}><Merge />Merge group <kbd>M</kbd></button>
              <button className="ghost" onClick={() => markUnknown.mutate()}><X />Mark unknown <kbd>U</kbd></button>
            </div>
            {similar.length > 0 && <div className="similar-groups"><small>POSSIBLE DUPLICATES</small>{similar.slice(0, 3).map(candidate => <button key={candidate.id} onClick={() => setMergeState({ sourceId: candidate.id, targetId: current.id })}><img src={mediaUrl(candidate.representative_url)} /><span>{candidate.display_name || candidate.code}<b>{candidate.face_count} faces · Compare and merge</b></span></button>)}</div>}
            {selectedFaces.length > 0 && <div className="selection-actions"><strong>{selectedFaces.length} face{selectedFaces.length > 1 ? 's' : ''} selected</strong><button onClick={() => move.mutate('unknown')}>Move to a new person</button><button onClick={() => move.mutate('low_confidence')}>Move to low quality</button></div>}
            <div className="review-nav"><button disabled={position <= 0} onClick={() => setSelected(visible[position - 1].id)}><ChevronLeft /></button><button disabled={position >= visible.length - 1} onClick={() => setSelected(visible[position + 1].id)}><ChevronRight /></button></div>
          </aside>
        </>
        : <div className="review-empty"><AlertCircle /><strong>This queue is clear.</strong><span>Choose another queue or improve the unreviewed groups.</span></div>}

    {mergeState && <MergeDialog
      source={clusters.find(cluster => cluster.id === mergeState.sourceId)}
      initialTargetId={mergeState.targetId}
      clusters={clusters}
      projectId={id}
      close={() => setMergeState(null)}
      done={targetId => { setMergeState(null); setSelected(targetId); invalidate() }}
    />}
  </div>
}

function QueueButton({ active, label, count, onClick }: { active: boolean; label: string; count: number; onClick: () => void }) {
  return <button className={active ? 'active' : ''} onClick={onClick}><span>{label}</span><b>{count}</b></button>
}

function ReviewCanvas({ cluster, faces, selectedFaces, setSelectedFaces }: { cluster: Cluster; faces: Face[]; selectedFaces: string[]; setSelectedFaces: (value: string[]) => void }) {
  const [hero, setHero] = useState(0)
  useEffect(() => setHero(0), [cluster.id])
  const active = faces[hero]
  return <section className="review-canvas">
    <div className="photo-stage">{active ? <img src={mediaUrl(active.original_url)} /> : <div className="no-photo"><Image />No preview</div>}<span>{cluster.photo_count} ORIGINAL PHOTOS</span></div>
    <div className="face-strip"><div><strong>Detected faces</strong><small>⌘-click any face that does not belong.</small></div><div className="faces">{faces.map((face, index) => <button key={face.id} className={`${hero === index ? 'active' : ''} ${selectedFaces.includes(face.id) ? 'selected' : ''}`} onClick={event => { if (event.metaKey || event.ctrlKey) setSelectedFaces(selectedFaces.includes(face.id) ? selectedFaces.filter(id => id !== face.id) : [...selectedFaces, face.id]); else setHero(index) }}><img src={mediaUrl(face.crop_url)} />{face.quality_status === 'auxiliary' && <em>PROFILE / LOW QUALITY</em>}<i /></button>)}</div></div>
  </section>
}

function LowQualityTray({ projectId, faces, clusters, refresh }: { projectId: string; faces: Face[]; clusters: Cluster[]; refresh: () => void }) {
  const [selected, setSelected] = useState<string[]>([])
  const [target, setTarget] = useState('')
  const sortedClusters = useMemo(() => [...clusters].sort(sortPeopleAlphabetically), [clusters])
  const promote = useMutation({ mutationFn: () => api.promoteLowQuality(projectId, selected, target || undefined), onSuccess: () => { setSelected([]); refresh() } })
  return <section className="low-quality-tray">
    <header><div><span>OPTIONAL RECOVERY</span><h2>Low-quality faces</h2><p>These blurry, tiny, or poorly lit detections are ignored by people counts and exports.</p></div><div><select value={target} onChange={event => setTarget(event.target.value)}><option value="">Create a new unknown person</option>{sortedClusters.map(cluster => <option value={cluster.id} key={cluster.id}>{cluster.display_name || cluster.code}</option>)}</select><button className="primary" disabled={!selected.length || promote.isPending} onClick={() => promote.mutate()}>Recover {selected.length || ''} face{selected.length === 1 ? '' : 's'}</button></div></header>
    <div className="low-face-grid">{faces.map(face => <button className={selected.includes(face.id) ? 'selected' : ''} key={face.id} onClick={() => setSelected(selected.includes(face.id) ? selected.filter(id => id !== face.id) : [...selected, face.id])}><img src={mediaUrl(face.crop_url)} /><span>{Math.round(face.quality_score * 100)}% quality</span></button>)}</div>
  </section>
}

function MergeDialog({ source, initialTargetId, clusters, projectId, close, done }: { source?: Cluster; initialTargetId?: string; clusters: Cluster[]; projectId: string; close: () => void; done: (targetId: string) => void }) {
  const [target, setTarget] = useState(initialTargetId || '')
  useEffect(() => setTarget(initialTargetId || ''), [initialTargetId, source?.id])
  useEffect(() => {
    const handler = (event: KeyboardEvent) => event.key === 'Escape' && close()
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [close])
  const candidates = useMemo(() => clusters
    .filter(cluster => cluster.id !== source?.id)
    .sort(sortPeopleAlphabetically), [clusters, source?.id])
  const targetCluster = clusters.find(cluster => cluster.id === target)
  const mutation = useMutation({ mutationFn: () => api.merge(projectId, source!.id, target), onSuccess: () => done(target) })
  if (!source) return null
  return <div className="modal-backdrop" onMouseDown={event => event.target === event.currentTarget && close()}><div className="modal merge-modal">
    <header><div><small>CONFIRM SAME PERSON</small><h2>Combine these groups?</h2></div><button className="icon" onClick={close} aria-label="Close merge dialog"><X /></button></header>
    <p className="merge-intro">The left group will be removed. Its faces and photos will move into the person selected on the right.</p>
    <div className="merge-comparison">
      <PersonMergePreview cluster={source} label="MOVE FACES FROM" />
      <span className="merge-direction"><Merge /></span>
      {targetCluster ? <PersonMergePreview cluster={targetCluster} label="KEEP THIS PERSON" /> : <div className="merge-placeholder"><span>KEEP THIS PERSON</span><strong>Select a person below</strong></div>}
    </div>
    <label className="merge-picker">Person to keep<select value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose a person</option>{candidates.map(cluster => <option value={cluster.id} key={cluster.id}>{cluster.display_name || cluster.code} · {cluster.face_count} faces</option>)}</select></label>
    {mutation.isError && <div className="error">The groups could not be merged. Nothing was changed.</div>}
    <footer><button className="ghost" onClick={close}>Cancel</button><button className="primary" disabled={!target || mutation.isPending} onClick={() => mutation.mutate()}>{mutation.isPending ? 'Combining…' : targetCluster ? `Merge into ${targetCluster.display_name || targetCluster.code}` : 'Choose a person to keep'}</button></footer>
  </div></div>
}

function PersonMergePreview({ cluster, label }: { cluster: Cluster; label: string }) {
  return <div className="merge-person"><span>{label}</span>{cluster.representative_url ? <img src={mediaUrl(cluster.representative_url)} /> : <div className="merge-person-empty" />}<strong>{cluster.display_name || cluster.code}</strong><small>{cluster.face_count} clear faces · {cluster.photo_count} photos</small></div>
}
