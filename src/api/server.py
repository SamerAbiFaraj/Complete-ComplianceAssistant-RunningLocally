import logging
import json
from pathlib import Path
from typing import Optional
from datetime import datetime

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import shutil

from config.setting import config
from src.ingestion.intake import FileIngestionManager, ProcessingStatus
from src.processing.engine import process_file
from src.storage.report_generator import generate_report, generate_batch_summary


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


app = FastAPI(
    title = "Local Compliance Assistant",
    description = "Privacy-first document compliance analysis - no cloud, no data sharing",
    version = "1.0.0"
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins = ["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"]
)

ingestion_manager = FileIngestionManager()
processing_results: dict = {}  # In-memory job tracker

# --- MODELS ----

class ProcessingJob(BaseModel):
    job_id: str
    status: str
    file_name: str
    created_at: str
    result: Optional[dict] = None
    error: Optional[str] = None


# --- BACKGROUND PROCESSING ---

def process_in_background(file_hash: str, ingested_file_dict: dict):
    """Run processing pipeline in background thread"""
    from src.ingestion.intake import IngestedFile, FileType
    
    try:
        processing_results[file_hash]["status"] = "processing"
        
        # Reconstruct IngestedFile from dict
        from pathlib import Path
        from datetime import datetime
        
        class MockIngestedFile:
            stored_path = Path(ingested_file_dict["stored_path"])
            file_type = FileType(ingested_file_dict["file_type"])
            original_path = Path(ingested_file_dict["original_name"])
            file_id = file_hash[:12]
        
        result_state = process_file(MockIngestedFile())
        report = generate_report(result_state)
        
        processing_results[file_hash]["status"] = "complete"
        processing_results[file_hash]["report"] = report
        processing_results[file_hash]["compliance_status"] = report["overall_status"]
        
    except Exception as e:
        logger.error(f"Processing failed for {file_hash}: {e}")
        processing_results[file_hash]["status"]= "failed"
        processing_results[file_hash]["error"] = str(e)
        


# --- ROUTES ---

@ app.get("/")
def root():
    return {
        "name": "Local Compliance Assistant",
        "version": "1.0.0",
        "status": "running",
        "models": {
            "llm": config.models.llm_model,
            "vision": config.models.vision_model,
            "embedding": config.models.embedding_model
        }
    }

@app.post("/upload")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """Upload a file for compliance analysis"""
    # Save upload temporarily
    temp_path = config.paths.uploads_dir/f"upload_{file.filename}"
    with open(temp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    
    try:
        ingested = ingestion_manager.ingest(temp_path)
    except ValueError as e:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(e))
    
    job_id = ingested.file_id
    
    # Register job
    processing_results[ingested.file_hash] = {
        "job_id": job_id,
        "status": "pending",
        "filename": file.filename,
        "created_at": datetime.now().isoformat()
    }
    
    # Start processing in background
    background_tasks.add_task(
        process_in_background,
        ingested.file_hash,
        {
            "stored_path": str(ingested.stored_path),
            "file_type": ingested.file_type.value,
            "original_name": file.filename
        }
    )
    
    return {
        "job_id": job_id,
        "filename": file.filename,
        "status": "queued",
        "check_status_url": f"/job/{job_id}"
    }
    
@app.get("/jobs/{job_id}")
def get_job_status(job_id: str):
    """Check processing status for a job."""
    # Find by job_id
    for file_hash, job in processing_results.items():
        if job.get("job_id") == job_id:
            return job
    
    raise HTTPException(status_code=404, detail=f"Job {job_id} not found")


@app.get("/jobs")
def list_jobs(status: Optional[str] = None):
    """List all processing jobs, optionally filtered by status."""
    jobs =  list(processing_results.values())
    if status:
        jobs = [j for j in jobs if j.get("status")== status]
    return {"total": len(jobs), "jobs": jobs}


@app.get("/reports")
def list_reports():
    """List all generated reports"""
    reports = []
    for path in sorted(config.paths.reports_dir.glob("*.json"),
                       key=lambda p: p.stat().st_mtime, reverse = True):
        if "batch_summary" not in path.name:
            with open(path) as f:
                data = json.load(f)
            reports.append({
                "report_id": data["report_id"],
                "file_name": data["file"].get("original_name"),
                "generated_at": data["generated_at"],
                "overall_status": data["compliance"]["overall_status"],
                "confidence": data["processing"]["confidence_score"],
                "high_issues": data["compliance"]["high_severity_issues"]
            })
    
    return {"total": len(reports), "reports": reports}


@app.get("/reports/{report_id}")
def get_report(report_id: str, format:str = "json"):
    """Download a specific report"""
    if format == "markdown":
        path = config.paths.reports_dir/f"{report_id}.md"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Report not found")
        return FileResponse(path, media_type="text/markdown", filename=f"{report_id}.md")
    else:
        path = config.paths.reports_dir/f"{report_id}.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail = "Report not found")
        with open(path) as f:
            return json.load(f)


@app.post("/batch-summary")
def create_batch_summary():
    """Generate a summary report across all comleted jobs."""
    completed = [
        j for j in processing_results.values() if j.get("status") == "complete" and j.get("report")
    ]
    
    if not completed:
        raise HTTPException(status_code=400, detail="No completed jobs to summarize")
    
    report_results = [
        {**j["report"], "filename": j["filename"]}
        for j in completed
    ]
    
    summary_path = generate_batch_summary(report_results)
    
    return {"summary_path": summary_path, "files_included": len(report_results)}


@app.get("/health")
def health_check():
    """Check that all required models are available"""
    import subprocess
    
    try:
        result = subprocess.run(
            ["ollama", "list"], capture_output=True, text=True, timeout=10
        )
        available_models = result.stdout
        
        llm_ok = config.models.llm_model in available_models
        vision_ok = config.models.vision_model in available_models
        embed_ok = config.models.embedding_model in available_models
        whisper_ok = Path(config.models.whisper_path).exists()
        
        return {
            "status": "healthy" if all([llm_ok, vision_ok]) else "degraded",
            "models": {
                "llm": "✓" if llm_ok else "✗ missing",
                "vision": "✓" if vision_ok else "✗ missing",
                "embeddings": "✓" if embed_ok else "✗ missing",
                "whisper": "✓" if whisper_ok else "✗ missing"
            }
        }
    except Exception as e:
        return {"status":"error", "detail": str(e)}
    

# --- RUN ---

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.server:app",
        host=config.api_host,
        port=config.api_port,
        reload=True,
        log_level="info"
    )