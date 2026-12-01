from app.ai.citizen_assistant import grounded_answer, rank_services, tokens

SERVICES=[{"id":"s1","name":"Income Certificate","code":"INC","short_description":"Certificate confirming income","full_description":"Apply to the department","eligibility_summary":["Resident"],"requirements":[{"title":"Income proof","mandatory":True,"description":"Recent proof"}],"processing_days":10,"fee_inr":0},{"id":"s2","name":"Residence Certificate","short_description":"Proof of residence","requirements":[],"processing_days":5,"fee_inr":20}]

def test_service_retrieval_ranks_relevant():
    result=rank_services("income proof certificate",SERVICES)
    assert result and result[0]["id"]=="s1"

def test_answer_includes_grounded_catalogue_details_and_source():
    result=grounded_answer("income certificate documents",SERVICES)
    assert "Income Certificate" in result["answer"]
    assert "Income proof" in result["answer"]
    assert result["sources"][0]["id"]=="s1"
    assert result["grounded"] is True

def test_no_match_does_not_invent_requirements():
    result=grounded_answer("how do I get a fishing license",SERVICES)
    assert "couldn't find supporting information" in result["answer"]
    assert result["sources"]==[]

def test_application_status_response():
    app={"referenceNumber":"JS-2026-123456","status":"under_officer_review","serviceName":"Income Certificate","updatedAt":"2026-12-02","requestedDocuments":[],"documents":[]}
    result=grounded_answer("track my application status",[],app)
    assert "under officer review" in result["answer"]
    assert result["sources"][0]["type"]=="application"

def test_missing_correction_data_is_cautious():
    app={"referenceNumber":"JS-2026-123456","status":"action_required","serviceName":"Service","updatedAt":"","requestedDocuments":["Proof of address"],"documents":[],"officerRemarks":"Please upload readable scan"}
    result=grounded_answer("missing documents correction",[],app)
    assert "Proof of address" in result["answer"]
    assert "readable scan" in result["answer"]
