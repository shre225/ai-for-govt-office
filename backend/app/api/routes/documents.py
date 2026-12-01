import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Application, Document, AuditLog, Requirement
from app.core.config import settings
from app.core.dependencies import current_user, role_required
from app.schemas.schemas import InspectIn
from app.ai.document_validator import validate_document, DocumentValidationError, MAX_FILE_BYTES

router = APIRouter(prefix="/documents", tags=["Documents"])


def out(d):
    return {
        "id": d.id,
        "applicationId": d.application_id,
        "requirementId": d.requirement_id,
        "documentType": d.document_type,
        "title": d.title,
        "fileName": d.file_name,
        "fileSizeBytes": d.file_size_bytes,
        "mimeType": d.mime_type,
        "previewUrl": "",
        "uploadedAt": d.uploaded_at.isoformat(),
        "status": d.status,
        "aiConfidence": 0,
        "aiNotes": "Verification pending",
        "extractedFields": [],
        "officerComment": d.officer_comment,
    }


def authorize_application_access(application, user, *, allow_upload=False):
    if user.role == "citizen":
        if application.citizen_id != user.id:
            raise HTTPException(403, "Not your application")
        return
    if user.role == "admin":
        return
    if user.role == "officer":
        # Officers may access only applications assigned to them, unless assignment
        # has not yet been made and the officer is reviewing the queue.
        if application.assigned_officer_id != user.id:
            raise HTTPException(403, "Application is not assigned to you")
        return
    raise HTTPException(403, "Insufficient permissions")


@router.post("/upload")
async def upload(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    # Parse multipart manually to make this endpoint tolerant of camelCase and
    # snake_case clients, and return actionable errors instead of FastAPI's
    # generic 422 for missing form fields.
    try:
        form = await request.form()
    except Exception as exc:
        raise HTTPException(400, "Upload must be a valid multipart/form-data request") from exc

    def form_value(*names):
        for name in names:
            value = form.get(name)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    applicationId = form_value("applicationId", "application_id")
    requirementId = form_value("requirementId", "requirement_id")
    documentType = form_value("documentType", "document_type")
    title = form_value("title")
    file = form.get("file")
    missing = [name for name, value in (("applicationId", applicationId), ("requirementId", requirementId), ("documentType", documentType), ("title", title), ("file", file)) if value is None]
    if missing:
        raise HTTPException(400, "Missing upload fields: " + ", ".join(missing))
    if not isinstance(file, UploadFile):
        # Starlette's UploadFile instance is accepted; defensive check for malformed clients.
        if not hasattr(file, "read") or not hasattr(file, "filename"):
            raise HTTPException(400, "The 'file' field must contain an uploaded file")

    a = db.query(Application).filter(Application.id == applicationId).first()
    if not a:
        raise HTTPException(404, "Application not found")
    authorize_application_access(a, user, allow_upload=True)

    requirement = db.query(Requirement).filter(
        Requirement.id == requirementId,
        Requirement.service_id == a.service_id,
    ).first()
    if not requirement:
        raise HTTPException(400, "Document requirement does not belong to this application's service")
    if documentType.strip().lower() != requirement.document_type.strip().lower():
        raise HTTPException(400, "Document type does not match the selected requirement")

    # Read only one byte beyond the configured limit to avoid unbounded memory use.
    content = file.file.read(MAX_FILE_BYTES + 1)
    try:
        detected_mime, file_hash = validate_document(content, file.filename or "", file.content_type or "")
    except DocumentValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    # Detect exact duplicates within this application using hashes of previously stored
    # documents. This avoids a schema migration for this initial hardening stage.
    for existing in db.query(Document).filter(Document.application_id == a.id, Document.requirement_id != requirementId).all():
        try:
            with open(existing.file_path, "rb") as prior:
                if __import__("hashlib").sha256(prior.read()).hexdigest() == file_hash:
                    raise HTTPException(409, "An identical document is already uploaded to this application")
        except HTTPException:
            raise
        except OSError:
            continue

    os.makedirs(settings.upload_dir, exist_ok=True)
    ext = Path(file.filename or "").suffix.lower()
    name = f"{uuid.uuid4()}{ext}"
    path = os.path.join(settings.upload_dir, name)
    with open(path, "xb") as stored_file:
        stored_file.write(content)

    replaced_paths = []
    try:
        d = Document(
            application_id=a.id,
            requirement_id=requirementId,
            document_type=documentType,
            title=title.strip() or requirement.title,
            file_name=file.filename or name,
            file_path=path,
            file_size_bytes=len(content),
            mime_type=detected_mime,
            status="pending",
        )
        db.add(d)
        db.flush()
        replaced = db.query(Document).filter(Document.application_id == a.id, Document.requirement_id == requirementId, Document.id != d.id).all()
        replaced_paths = [old.file_path for old in replaced]
        for old in replaced:
            db.delete(old)
        db.add(AuditLog(
            actor_id=user.id,
            action="DOCUMENT_UPLOADED",
            target_type="document",
            target_id=str(d.id),
            details=f"{d.file_name};sha256={file_hash}",
        ))
        db.commit()
        db.refresh(d)
        # Remove replaced files only after the new upload and DB transaction succeed.
        for old_path in replaced_paths:
            try:
                os.remove(old_path)
            except OSError:
                pass
        return out(d)
    except Exception:
        db.rollback()
        try:
            os.remove(path)
        except OSError:
            pass
        raise


@router.get("/{did}/file")
def get_document_file(did: str, db: Session = Depends(get_db), user=Depends(current_user)):
    d = db.query(Document).filter(Document.id == did).first()
    if not d:
        raise HTTPException(404, "Document not found")
    a = db.query(Application).filter(Application.id == d.application_id).first()
    if not a:
        raise HTTPException(404, "Application not found")
    authorize_application_access(a, user)
    # Resolve both paths to prevent traversal and ensure files stay inside upload storage.
    root = Path(settings.upload_dir).resolve()
    stored = Path(d.file_path).resolve()
    try:
        stored.relative_to(root)
    except ValueError:
        raise HTTPException(404, "Document file not found")
    if not stored.is_file():
        raise HTTPException(404, "Document file not found")
    return FileResponse(
        str(stored), media_type=d.mime_type or "application/octet-stream",
        filename=d.file_name, headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    )


@router.delete("/{did}")
def delete(did: str, db: Session = Depends(get_db), user=Depends(current_user)):
    d = db.query(Document).filter(Document.id == did).first()
    if not d:
        raise HTTPException(404, "Document not found")
    a = db.query(Application).filter(Application.id == d.application_id).first()
    if not a:
        raise HTTPException(404, "Application not found")
    authorize_application_access(a, user)
    try:
        os.remove(d.file_path)
    except OSError:
        pass
    db.delete(d)
    db.add(AuditLog(actor_id=user.id, action="DOCUMENT_DELETED",
                     target_type="document", target_id=d.id, details=d.file_name))
    db.commit()
    return {"ok": True}


@router.patch("/{did}/inspect")
def inspect(
    did: str,
    data: InspectIn,
    db: Session = Depends(get_db),
    off=Depends(role_required("officer", "admin")),
):
    d = db.query(Document).filter(Document.id == did).first()
    if not d:
        raise HTTPException(404, "Document not found")
    a = db.query(Application).filter(Application.id == d.application_id).first()
    if not a:
        raise HTTPException(404, "Application not found")
    authorize_application_access(a, off)
    allowed_statuses = {"pending", "verified", "rejected", "review"}
    if data.status not in allowed_statuses:
        raise HTTPException(400, "Invalid document inspection status")
    d.status = data.status
    d.officer_comment = data.officerComment
    db.add(AuditLog(actor_id=off.id, action="DOCUMENT_INSPECTED",
                     target_type="document", target_id=d.id, details=data.status))
    db.commit()
    db.refresh(d)
    return out(d)

@router.get("/{did}/indicators")
def document_indicators(did: str, db: Session = Depends(get_db), user=Depends(role_required("officer", "admin"))):
    """Phase 9: advisory document indicators for an authorized officer/admin."""
    d = db.query(Document).filter(Document.id == did).first()
    if not d:
        raise HTTPException(404, "Document not found")
    a = db.query(Application).filter(Application.id == d.application_id).first()
    if not a:
        raise HTTPException(404, "Application not found")
    authorize_application_access(a, user)
    root = Path(settings.upload_dir).resolve()
    stored = Path(d.file_path).resolve()
    try:
        stored.relative_to(root)
    except ValueError:
        raise HTTPException(404, "Document file not found")
    if not stored.is_file():
        raise HTTPException(404, "Document file not found")

    from app.ai.document_indicators import analyze_document_indicators
    from app.models.verification import VerificationRun
    latest = db.query(VerificationRun).filter(VerificationRun.application_id == a.id).order_by(VerificationRun.created_at.desc()).first()
    ocr_text = ""
    if latest and isinstance(latest.report, dict):
        for item in latest.report.get("documents", []):
            if item.get("documentId") == d.id:
                ocr_text = item.get("ocrText", "") or ""
                break
    result = analyze_document_indicators(str(stored), d.document_type, ocr_text)
    db.add(AuditLog(actor_id=user.id, action="DOCUMENT_INDICATORS_VIEWED", target_type="document", target_id=d.id, details="Phase 9 advisory indicator analysis"))
    db.commit()
    return result
