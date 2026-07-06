export type Project={id:string;name:string;slug:string;event_date:string;location?:string;event_type?:string;input_folder:string;output_folder:string;notes?:string;recursive:boolean;status:string;archived_at?:string;created_at:string;updated_at:string;total_photos:number;total_faces:number;total_clusters:number;named_people:number;unknown_people:number;ambiguous_people:number;low_quality_faces:number;clear_faces:number;auxiliary_attached_faces:number;unresolved_low_quality_faces:number}
export type Cluster={id:string;project_id:string;code:string;display_name?:string;folder_name?:string;category:string;status:string;representative_face_id?:string;suggested_known_person_id?:string;suggestion_confidence?:number;face_count:number;auxiliary_face_count:number;photo_count:number;distinct_photo_count:number;representative_url?:string;review_confidence:number;review_priority:number;ambiguity_reason?:string;quality_summary:{clear_faces?:number;auxiliary_faces?:number;photos?:number;median_quality?:number;median_similarity?:number};review_queue:'confident'|'attention'|'unknown'|'reviewed'}
export type Face={id:string;photo_id:string;cluster_id?:string;quality_status:string;quality_score:number;crop_url:string;context_crop_url?:string;original_url:string;yaw?:number;auxiliary_match_confidence?:number}
export type Job={id:string;project_id:string;kind:string;status:string;progress:number;message?:string;cancel_requested:boolean;created_at:string;updated_at:string}
export type KnownPerson={id:string;display_name:string;folder_name:string;category:string;notes?:string;representative_face_path?:string;representative_url?:string;embedding_count:number;created_at:string}
export type VersionInfo={app_version:string;backend_version:string;schema_revision?:string;packaged:boolean;data_dir:string}
export type ModelInfo={ready:boolean;error?:string;model_path:string;license:string;provisioning?:{ready:boolean;copied:boolean;downloaded?:boolean;missing:string[];source?:string|null;error?:string}}
let apiBase=''
let apiToken=''
export const configureApi=(base:string,token:string)=>{apiBase=base.replace(/\/$/,'');apiToken=token}
export const apiUrl=(path:string,tokenInQuery=false)=>{const url=`${apiBase}${path.startsWith('/')?path:`/${path}`}`;if(!tokenInQuery||!apiToken)return url;return `${url}${url.includes('?')?'&':'?'}token=${encodeURIComponent(apiToken)}`}
export const mediaUrl=(path?:string)=>path?apiUrl(path,true):''
export const eventUrl=(path:string)=>apiUrl(path,true)
const json=async<T>(path:string,init?:RequestInit):Promise<T>=>{const res=await fetch(apiUrl(path),{...init,headers:{'Content-Type':'application/json',...(apiToken?{'X-BroSnap-Token':apiToken}:{}),...init?.headers}});if(!res.ok){const body=await res.json().catch(()=>({detail:res.statusText}));throw new Error(body.detail||'Request failed')}return res.status===204?undefined as T:res.json()}
export const api={
 projects:(archived=false)=>json<Project[]>(`/api/projects?include_archived=${archived}`),
 project:(id:string)=>json<Project>(`/api/projects/${id}`),
 createProject:(body:unknown)=>json<Project>('/api/projects',{method:'POST',body:JSON.stringify(body)}),
 importPhotos:(id:string)=>json(`/api/projects/${id}/import`,{method:'POST'}),
 process:(id:string)=>json<Job>(`/api/projects/${id}/process`,{method:'POST'}),
 jobs:(id:string)=>json<Job[]>(`/api/projects/${id}/jobs?limit=1`),
 clusters:(id:string,queue='')=>json<Cluster[]>(`/api/projects/${id}/clusters${queue?`?queue=${queue}`:''}`),
 faces:(id:string)=>json<Face[]>(`/api/clusters/${id}/faces`),
 updateCluster:(id:string,body:unknown)=>json<Cluster>(`/api/clusters/${id}`,{method:'PATCH',body:JSON.stringify(body)}),
 rebuildClusters:(id:string)=>json(`/api/projects/${id}/clusters/rebuild`,{method:'POST'}),
 similarClusters:(id:string)=>json<Cluster[]>(`/api/clusters/${id}/similar`),
 lowQualityFaces:(id:string)=>json<Face[]>(`/api/projects/${id}/low-quality-faces`),
 promoteLowQuality:(id:string,face_ids:string[],target_cluster_id?:string)=>json<Cluster>(`/api/projects/${id}/low-quality-faces/promote`,{method:'POST',body:JSON.stringify({face_ids,target_cluster_id,create_status:'unknown'})}),
 merge:(projectId:string,source:string,target:string)=>json(`/api/projects/${projectId}/clusters/merge`,{method:'POST',body:JSON.stringify({source_cluster_id:source,target_cluster_id:target})}),
 move:(projectId:string,face_ids:string[],target_cluster_id?:string,create_status='unknown')=>json(`/api/projects/${projectId}/faces/move`,{method:'POST',body:JSON.stringify({face_ids,target_cluster_id,create_status})}),
 undo:(id:string)=>json(`/api/projects/${id}/undo`,{method:'POST'}),
 saveKnown:(id:string)=>json<KnownPerson>(`/api/clusters/${id}/known-person`,{method:'POST'}),
 known:()=>json<KnownPerson[]>('/api/known-people'),
 deleteKnown:(id:string)=>json(`/api/known-people/${id}`,{method:'DELETE'}),
 export:(id:string,crops:boolean)=>json<{export_path:string}>(`/api/projects/${id}/export`,{method:'POST',body:JSON.stringify({include_face_crops:crops})}),
 archive:(id:string)=>json(`/api/projects/${id}/archive`,{method:'POST'}),
 restore:(id:string)=>json(`/api/projects/${id}/restore`,{method:'POST'}),
 model:()=>json<ModelInfo>('/api/model'),
 version:()=>json<VersionInfo>('/api/version'),
 browse:(path:string)=>json<{path:string;parent?:string;writable:boolean;entries:{name:string;path:string;writable:boolean}[]}>(`/api/filesystem?path=${encodeURIComponent(path||'~')}`),
 pickFolder:(purpose:'input'|'output')=>json<{path:string|null;cancelled:boolean}>(`/api/filesystem/pick-folder?purpose=${purpose}`,{method:'POST'}),
}
