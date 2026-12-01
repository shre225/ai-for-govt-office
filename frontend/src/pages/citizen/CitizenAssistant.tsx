import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { apiClient } from '../../services/api';
import { applicationService } from '../../services/applicationService';
import type { Application } from '../../types/application';

interface Source { id: string; title: string; type: string }
interface Message { role: 'user'|'assistant'; text: string; sources?: Source[] }

export function CitizenAssistant() {
  const [messages,setMessages]=useState<Message[]>([{role:'assistant',text:'Hello! I can help explain configured government services, listed requirements and your application status. I only use information available in JanSahayak and will say when I cannot find an answer.'}]);
  const [question,setQuestion]=useState('');
  const [apps,setApps]=useState<Application[]>([]);
  const [selected,setSelected]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>{ void applicationService.getMyApplications().then(setApps).catch(()=>setApps([])); },[]);
  async function submit(e:FormEvent){e.preventDefault(); const q=question.trim();if(!q||busy)return;setError('');setMessages(m=>[...m,{role:'user',text:q}]);setQuestion('');setBusy(true);
    try { const {data}=await apiClient.post('/assistant/chat',{message:q,application_id:selected||null});setMessages(m=>[...m,{role:'assistant',text:data.answer,sources:data.sources||[]}]); }
    catch(err:any){setError(err?.response?.data?.detail||'The assistant could not connect. Please retry or consult the service page.');}
    finally{setBusy(false);}
  }
  return <div className="container-fluid" style={{maxWidth:1000}}>
    <div className="mb-3"><h1 className="h3 fw-bold"><i className="bi bi-chat-dots me-2 text-primary"/>JanSahayak Citizen Assistant</h1><p className="text-muted">Answers are grounded in the configured service catalogue and your own application records. No official eligibility decisions.</p></div>
    <div className="js-card p-3 mb-3"><label className="form-label fw-semibold" htmlFor="assistant-app">Context for application-specific questions (optional)</label><select id="assistant-app" className="form-select" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Service catalogue only</option>{apps.map(a=><option key={a.id} value={a.id}>{a.referenceNumber} — {a.serviceName} ({a.status.replaceAll('_',' ')})</option>)}</select><small className="text-muted">Application information is only retrieved for applications belonging to your account.</small></div>
    <div className="js-card p-3" style={{minHeight:420}}><div className="d-flex flex-column gap-3 mb-3" style={{maxHeight:440,overflowY:'auto'}}>{messages.map((m,i)=><div key={i} className={`p-3 rounded ${m.role==='user'?'bg-primary text-white align-self-end':'bg-light align-self-start'}`} style={{maxWidth:'92%',whiteSpace:'pre-wrap'}}><div className="small fw-semibold mb-1">{m.role==='user'?'You':'JanSahayak'}</div>{m.text}{m.sources?.length? <div className="mt-2 small border-top pt-2"><strong>Sources:</strong>{m.sources.map(s=><div key={s.id}>{s.title}</div>)}</div>:null}</div>)}</div>{busy&&<div className="text-muted small mb-2"><span className="spinner-border spinner-border-sm me-2"/>Retrieving information…</div>}{error&&<div className="alert alert-danger">{error}</div>}
      <form onSubmit={submit} className="d-flex gap-2"><textarea className="form-control" rows={2} maxLength={1500} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Ask about a service, documents, procedure or selected application…" disabled={busy}/><button className="btn btn-gov-primary align-self-end" type="submit" disabled={busy||!question.trim()}><i className="bi bi-send me-1"/>Send</button></form></div>
    <div className="alert alert-info mt-3 small"><i className="bi bi-info-circle me-2"/>The assistant may not know all departmental rules. It cannot approve applications, predict outcomes or replace official instructions.</div>
  </div>;
}
