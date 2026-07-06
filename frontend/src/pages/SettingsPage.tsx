import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, Database, Folder, Info, LockKeyhole, ScanFace, TriangleAlert } from 'lucide-react'
import { api } from '../api'

export default function SettingsPage() {
  const version = useQuery({ queryKey: ['version'], queryFn: api.version })
  const model = useQuery({ queryKey: ['model'], queryFn: api.model })
  const loading = version.isLoading || model.isLoading
  const modelDetail = model.data?.ready
    ? model.data.model_path
    : model.data?.provisioning?.error
      ? `Download failed: ${model.data.provisioning.error}`
      : model.data?.error || `Missing: ${model.data?.provisioning?.missing?.join(', ') || 'model files'}`
  if (loading) return <div className="loading">Loading application details…</div>
  return <div className="page settings-page">
    <header className="page-head"><div><span className="eyebrow">APPLICATION</span><h1>Settings &amp; about</h1><p>Runtime details for this private BroSnap installation.</p></div></header>
    <section className="settings-lines">
      <Setting icon={<Info/>} label="BroSnap version" value={version.data?.app_version || __APP_VERSION__} detail={`Backend ${version.data?.backend_version || 'unavailable'} · Schema ${version.data?.schema_revision || 'not initialized'}`} />
      <Setting icon={<Database/>} label="Local data" value={version.data?.data_dir || 'Unavailable'} detail="Database, derived faces, embeddings, logs and settings remain on this computer." />
      <Setting icon={<ScanFace/>} label="Face recognition model" value={model.data?.ready ? 'Ready' : 'Needs attention'} detail={modelDetail} good={model.data?.ready} />
      <Setting icon={<LockKeyhole/>} label="Privacy" value="Local processing only" detail="BroSnap does not upload event photos, face crops or embeddings to a cloud service." good />
      <Setting icon={<Folder/>} label="Original photos" value="Referenced in place" detail="Originals remain in their selected folders and are copied only during export." good />
    </section>
    <div className="model-license"><TriangleAlert/><p><strong>Evaluation model notice</strong><span>{model.data?.license || 'InsightFace pretrained model terms apply.'}</span></p></div>
  </div>
}

function Setting({ icon, label, value, detail, good }: { icon: React.ReactNode; label: string; value: string; detail: string; good?: boolean }) {
  return <div className="setting-line"><i>{icon}</i><div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>{good && <CheckCircle2 className="setting-ok"/>}</div>
}
