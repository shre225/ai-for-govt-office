from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.models import Application,User,Service,AuditLog
from app.models.verification import VerificationRun
from app.schemas.schemas import OfficerReviewIn
from app.ai.officer_review import apply_finding_reviews, build_review_queue_item
from app.schemas.schemas import DecisionIn
from app.core.dependencies import role_required
from app.api.routes.applications import app_out
router=APIRouter(prefix="/officer",tags=["Officer"])
@router.get("/applications")
def all_apps(db:Session=Depends(get_db),off=Depends(role_required("officer","admin"))):
    query=db.query(Application).order_by(Application.updated_at.desc())
    if off.role == "officer": query=query.filter(Application.assigned_officer_id==off.id)
    return [app_out(a,db) for a in query.all()]
@router.post("/applications/{aid}/decision")
def decision(aid:str,data:DecisionIn,db:Session=Depends(get_db),off=Depends(role_required("officer","admin"))):
 a=db.query(Application).filter(Application.id==aid).first()
 if not a: raise HTTPException(404,"Application not found")
 if data.decision not in ["approved","rejected","action_required"]: raise HTTPException(400,"Invalid decision")
 a.status=data.decision;a.officer_remarks=data.remarks;a.assigned_officer_id=off.id;a.requested_documents=data.requestedDocuments if data.decision=="action_required" else []
 db.add(AuditLog(actor_id=off.id,action="APPLICATION_DECISION",target_type="application",target_id=a.id,details=data.decision+": "+data.remarks));db.commit();db.refresh(a);return app_out(a,db)


@router.get("/review-queue")
def review_queue(db:Session=Depends(get_db),off=Depends(role_required("officer","admin"))):
    items=[]
    app_query=db.query(Application).order_by(Application.updated_at.desc())
    if off.role == "officer": app_query=app_query.filter(Application.assigned_officer_id==off.id)
    apps=app_query.all()
    for a in apps:
        latest=db.query(VerificationRun).filter(VerificationRun.application_id==a.id).order_by(VerificationRun.created_at.desc()).first()
        if a.status not in ("approved", "rejected"):
            items.append(build_review_queue_item(a,latest))
    return items

@router.post("/applications/{aid}/review")
def review_findings(aid:str,data:OfficerReviewIn,db:Session=Depends(get_db),off=Depends(role_required("officer","admin"))):
    a=db.query(Application).filter(Application.id==aid).first()
    if not a: raise HTTPException(404,"Application not found")
    if off.role == "officer" and a.assigned_officer_id != off.id: raise HTTPException(403,"Application is not assigned to you")
    run=db.query(VerificationRun).filter(VerificationRun.application_id==aid).order_by(VerificationRun.created_at.desc()).first()
    if not run: raise HTTPException(409,"Run verification before reviewing findings")
    try:
        updated=apply_finding_reviews(run.report or {},[u.model_dump() for u in data.updates],off.id,data.reviewNote)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    run.report=updated
    a.assigned_officer_id=off.id
    a.status="under_officer_review"
    db.add(AuditLog(actor_id=off.id,action="FINDINGS_REVIEWED",target_type="verification_run",target_id=run.id,details=f"Reviewed {len(data.updates)} finding(s); note: {data.reviewNote[:500]}"))
    db.commit()
    return {"applicationId":aid,"verificationRunId":run.id,"humanReview":updated.get("humanReview"),"findings":updated.get("findings",[])}

@router.get("/operational-metrics")
def operational_metrics(off=Depends(role_required("officer","admin"))):
    """Aggregate, non-content telemetry. Officer/admin only; no OCR text or extracted values."""
    from app.ai.operations import snapshot
    return snapshot()

@router.get("/verification-analytics")
def verification_analytics(db:Session=Depends(get_db),off=Depends(role_required("officer","admin"))):
    """Transparent aggregate queue and verification counts, not applicant risk ranking."""
    from sqlalchemy import func
    from app.models.verification import VerificationRun
    app_query=db.query(Application)
    if off.role=="officer": app_query=app_query.filter(Application.assigned_officer_id==off.id)
    apps=app_query.all()
    statuses={}
    for item in apps: statuses[item.status]=statuses.get(item.status,0)+1
    runs=db.query(VerificationRun).join(Application,VerificationRun.application_id==Application.id)
    if off.role=="officer": runs=runs.filter(Application.assigned_officer_id==off.id)
    return {"applications_visible":len(apps),"status_counts":statuses,"verification_runs":runs.count(),"queue_note":"Counts are operational workload indicators only. They are not automated eligibility or fraud rankings."}
