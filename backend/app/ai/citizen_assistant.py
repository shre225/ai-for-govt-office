"""Retrieval-grounded citizen assistant: answer only from retrieved application/service facts."""
from __future__ import annotations
import re
from typing import Any

STOP = {"what", "how", "where", "when", "can", "could", "would", "please", "tell", "me", "about", "the", "a", "an", "is", "are", "for", "to", "of", "my", "your", "i", "do", "does", "get", "need", "required", "documents", "document", "service", "services", "application", "apply"}

def tokens(text: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9]+", (text or "").lower()) if x not in STOP and len(x) > 1}

def rank_services(question: str, services: list[dict[str, Any]]) -> list[dict[str, Any]]:
    q=tokens(question)
    scored=[]
    for s in services:
        corpus=" ".join(str(s.get(k,"")) for k in ("name","code","department","category","short_description","full_description","eligibility_summary"))
        match=len(q & tokens(corpus))
        if match: scored.append((match,s))
    scored.sort(key=lambda x:x[0], reverse=True)
    return [s for _,s in scored[:4]]

def grounded_answer(question: str, service_records: list[dict[str, Any]], application_record: dict[str,Any]|None=None) -> dict[str,Any]:
    q=(question or "").strip()
    if not q: return {"answer":"Please ask a question about a government service or your application.","sources":[],"grounded":True}
    if application_record and any(k in q.lower() for k in ("status","track","progress","missing","correction","documents","remark")):
        app=application_record
        sources=[{"id":"application","title":f"Application {app.get('referenceNumber','')}","type":"application"}]
        missing=app.get("requestedDocuments") or []
        docs=app.get("documents") or []
        if "missing" in q.lower() or "correction" in q.lower() or "document" in q.lower():
            details=[]
            if missing: details.append("Officer-requested items: " + ", ".join(map(str,missing)))
            absent=[d.get("title") or d.get("documentType") for d in docs if str(d.get("status","")).lower() in ("missing","rejected","action_required")]
            if absent: details.append("Document items marked for attention: " + ", ".join(absent))
            if app.get("officerRemarks"): details.append("Officer remarks: " + str(app["officerRemarks"]))
            answer="\n".join(details) if details else "No outstanding document request or correction details are recorded in the application data currently available. Check the application page for the latest updates."
        else:
            answer=f"Application {app.get('referenceNumber','')} is currently recorded as **{app.get('status','unknown').replace('_',' ')}** for {app.get('serviceName','the service')}. Last updated: {app.get('updatedAt','not recorded')}. This is the portal's recorded status, not a decision prediction."
        return {"answer":answer,"sources":sources,"grounded":True}
    matched=rank_services(q,service_records)
    if not matched:
        return {"answer":"I couldn't find supporting information in the currently configured service catalogue. I don't want to guess. Please check the service details page or contact the responsible department.","sources":[],"grounded":True}
    parts=[]; sources=[]
    for s in matched:
        sid=s.get("id"); sources.append({"id":sid,"title":s.get("name","Government service"),"type":"service"})
        if s.get("short_description"): parts.append(f"**{s.get('name')}**: {s.get('short_description')}")
        if s.get("full_description"): parts.append(str(s.get("full_description")))
        if s.get("eligibility_summary"):
            es=s.get("eligibility_summary"); parts.append("Eligibility information listed: " + ("; ".join(map(str,es)) if isinstance(es,list) else str(es)))
        req=s.get("requirements") or []
        if req:
            parts.append("Documents listed for this service: " + "; ".join(f"{r.get('title','Document')} ({'mandatory' if r.get('mandatory') else 'optional'})" + (f" — {r.get('description')}" if r.get('description') else "") for r in req))
        if s.get("processing_days") is not None: parts.append(f"Listed processing time: {s['processing_days']} days (catalogue estimate).")
        if s.get("fee_inr") is not None: parts.append(f"Listed fee: ₹{s['fee_inr']}.")
    answer="\n\n".join(parts)
    answer += "\n\nThese details are retrieved from JanSahayak's configured service catalogue. The assistant does not make an official eligibility decision."
    return {"answer":answer,"sources":sources,"grounded":True}
