"""Integrated Phase 1 validation foundation + Phase 2 OCR + Phase 3 extraction."""
from app.ai.ocr_v2 import process_document
from app.ai.extraction_v2 import extract_structured_v2
from app.ai.rules_engine import evaluate_rules

def run_document_pipeline(document, api_key=None, model='gemini-2.5-flash'):
    ocr=process_document(document.file_path,document.mime_type)
    text=ocr.get('text','')
    extraction=extract_structured_v2(text,document.document_type,api_key,model)
    return {
        'ocr_text':text,
        'ocr_engine':ocr.get('engine','ocr_v2'),
        'ocr_status':ocr.get('status','failed'),
        'ocr_pages':ocr.get('pages',[]),
        'ocr_flags':ocr.get('flags',[]),
        'ocr_error':ocr.get('error'),
        'fields':extraction.get('fields',{}),
        'field_details':extraction.get('field_details',{}),
        'extraction_status':extraction.get('status'),
        'prompt_version':extraction.get('prompt_version'),
        'notes':extraction.get('notes',''),
    }

def run_rules(form_data,rules): return evaluate_rules(form_data,rules)
