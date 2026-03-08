import json
import logging
import base64
import subprocess
import tempfile
import os
from pathlib import Path
from typing import TypedDict, Optional, Any
from datetime import datetime
import ollama
import fitz
from PIL import Image
import io
from langgraph.graph import StateGraph, END
from config.setting import config
from src.ingestion.intake import IngestedFile, FileType, ProcessingStatus


logger = logging.getLogger(__name__)

# --- STATE ---

class ProcessingState(TypedDict):
    file: dict                   # Serialized IngestedFile
    raw_content: str             # Extracted text/transcript
    visual_data: Optional[dict]  # Vision extraction results
    structured_data: dict        # LLM-extracted structured data
    compliance_flags: list[dict] # Rule violations found
    confidence_score: float      # 0-1 overall extraction confidence
    retry_count: int
    errors: list[str]
    processing_steps: list[str]  # Audit trail
    

# --- UTILITY FUNCTIONS ---

def image_to_b64(path: str, max_size: int = 1024) -> str:
    with Image.open(path) as img:
        if max(img.size)> max_size:
            ratio = max_size / max(img.size)
            img = img.resize(
                (int(img.width * ratio), int(img.height * ratio)),
                Image.LANCZOS
            )
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        buf.seek(0)
        return base64.b64encode(buf.read()).decode("utf-8")


def parse_llm_json(raw: str) -> dict:
    """Robustly parse JSON from LLM output"""
    clean = raw.strip()
    
    # Strip markdown fences
    if "```" in clean:
        parts = clean.split("```")
        for part in parts[1::2]: # Every odd part is code block content
            candidate = part.lstrip("json").strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
            
    # Direct parse
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        pass
    
    # Find JSON object in mixed text
    import re
    matches = re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', clean, re.DOTALL)
    for match in reversed(matches):  # Largest match first
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    
    return {"raw_text": raw, "parse_failed": True}

def query_llm(prompt: str, system: str = None, temperature: float = None)-> str:
    messages = []
    if system:
        messages.append({
            "role": "system",
            "content":system
        })
    
    messages.append({
        "role": "user",
        "content": prompt
    })
    
    response = ollama.chat(
        model=config.models.llm_model,
        messages=messages,
        options= {
            "temperature": temperature or config.models.llm_temperature,
            "num_predict": config.models.llm_max_tokens
        }
    )
    return response["message"]["content"]

def query_vision(image_b64: str, prompt: str, system: str = None) -> str:
    messages = []
    if system:
        messages.append({
            "role": "system",
            "content": system
        })
    messages.append({
        "role": "user",
        "content": prompt
    })
    
    response = ollama.chat(
        model=config.models.vision_model,
        messages=messages,
        options={"temperature": config.models.llm_temperature}
    )
    
    return response["message"]["content"]

# --- PROCESSING NODES ---

def node_load_content(state: ProcessingState) -> ProcessingState:
    """Extract raw content from the file"""
    file_path = state["file"]["stored_path"]
    file_type = state["file"]["file_type"]
    steps = state["processing_steps"] + ["load_content"]
    
    try:
        if file_type == "document":
            path = Path(file_path)
            if path.suffix.lower()==".pdf":
                doc = fitz.open(file_path)
                text = "\n\n".join(p.get_text() for p in doc)
            else:
                text = path.read_text(encoding="utf-8", errors="ignore")
                
            return {**state, "raw_content": text, "processing_steps": steps}

        elif file_type == "audio":
            # Transcribe with Whisper
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name
            
            try:
                from pydub import AudioSegment
                audio = AudioSegment.from_file(file_path)
                audio = audio.set_frame_rate(16000).set_channels(1)
                audio.export(tmp_path, format="wav")
                
                result = subprocess.run(
                    [config.models.whisper_path,
                     "-m", config.models.whisper_model,
                     "-f", tmp_path, "--no-timestamps"],
                    capture_output = True,
                    text=True,
                    timeout=300
                )
                transcript = result.stdout.strip()
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            
            return {**state, "raw_content": transcript, "processing_steps": steps}
        
        elif file_type == "image":
            # For images, raw content is a basic description
            img_b64 = image_to_b64(file_path)
            description = query_vision(
                img_b64,
                "Describe this image in details. What type of document or content is shown?"
            )
            return {
                **state, "raw_content":description,
                "visual_data": {"image_b64": img_b64,"description":description},
                "processing_steps": steps
            }
            
    except Exception as e:
        error_msg = f"Content loading failed: {e}"
        logger.error(error_msg)
        return {
            **state,
            "errors": state["errors"]+[error_msg],
            "processing_steps": steps
        }

def node_classify_and_extract(state: ProcessingState) -> ProcessingState:
    """Classify document type and extract structured data."""
    steps = state["processing_steps"] + ["classify_and_extract"]
    file_type = state["file"]["file_type"]
    
    if not state.get("raw_content") and not state.get("visual_data"):
        return {**state, "processing_steps": steps,
                "errors": state["errors"] + ["No content to classify"]}
    
    try:
        if file_type == "image" and state.get("visual_data"):
            img_b64 = state["visual_data"]["image_b64"]
            
            # Classify image type
            kind = query_vision(
                img_b64,
                "What type is this? Reply with ONE word only: "
                "contract, invoice, receipt, form, inspection, photo, diagram, other"
            ).strip().lower().split()[0]
            
            # Extract based on type
            if kind in ("contract",):
                prompt = """Extract from this contract. Return ONLY JSON:
                    {
                    "document_type": "contract",
                    "parties": [],
                    "effective_date": null,
                    "expiry_date": null,
                    "key_terms": [],
                    "governing_law": null,
                    "payment_terms": null,
                    "termination_clause": null,
                    "auto_renewal": null,
                    "missing_elements": []
                    }"""
            elif kind in ("invoice", "receipt"):
                prompt = """Extract from this financial document. Return ONLY JSON:
                    {
                    "document_type": "invoice",
                    "vendor": null,
                    "date": null,
                    "due_date": null,
                    "total_amount": null,
                    "currency": null,
                    "line_items": [],
                    "payment_status": null,
                    "missing_elements": []
                    }"""
            elif kind in ("inspection", "form"):
                prompt = """Extract from this inspection/form document. Return ONLY JSON:
                    {
                    "document_type": "inspection",
                    "subject": null,
                    "inspector": null,
                    "inspection_date": null,
                    "location": null,
                    "condition_rating": null,
                    "findings": [],
                    "deficiencies": [],
                    "recommendations": [],
                    "sign_off": null,
                    "missing_elements": []
                    }"""
            else:
                prompt = """Extract key information. Return ONLY JSON:
                    {
                    "document_type": "general",
                    "title": null,
                    "date": null,
                    "summary": null,
                    "key_points": [],
                    "people_mentioned": [],
                    "action_items": [],
                    "missing_elements": []
                    }"""
            
            raw = query_vision(img_b64, prompt)
            extracted = parse_llm_json(raw)
            
        elif file_type == "audio":
            transcript = state["raw_content"]
            
            raw = query_llm(
                f"""Analyze this meeting/conversation transcript. Return ONLY JSON:
                    {{
                    "document_type": "meeting_transcript",
                    "meeting_date": null,
                    "participants": [],
                    "summary": null,
                    "decisions_made": [],
                    "action_items": [{{"task": "", "owner": "", "due_date": null}}],
                    "open_questions": [],
                    "next_steps": [],
                    "missing_elements": []
                    }}

TRANSCRIPT:
{transcript[:6000]}"""
            )
            extracted = parse_llm_json(raw)
            
        else:  # document
            content = state["raw_content"]
            
            # First classify
            doc_type = query_llm(
                f"Classify this document type. Reply with ONE word: "
                f"contract, invoice, policy, report, correspondence, meeting_notes, other\n\n"
                f"{content[:500]}"
            ).strip().lower().split()[0]
            
            if doc_type == "contract":
                prompt = f"""Extract from this contract. Return ONLY JSON:
                    {{
                    "document_type": "contract",
                    "parties": [],
                    "effective_date": null,
                    "expiry_date": null,
                    "value": null,
                    "governing_law": null,
                    "key_obligations": [],
                    "termination_conditions": null,
                    "auto_renewal": null,
                    "dispute_resolution": null,
                    "missing_elements": []
                    }}

CONTRACT TEXT:
{content[:7000]}"""
            elif doc_type == "policy":
                prompt = f"""Extract from this policy document. Return ONLY JSON:
{{
  "document_type": "policy",
  "policy_name": null,
  "version": null,
  "effective_date": null,
  "review_date": null,
  "scope": null,
  "key_requirements": [],
  "responsibilities": [],
  "exceptions": [],
  "missing_elements": []
}}

POLICY TEXT:
{content[:7000]}"""
            else:
                prompt = f"""Extract key information. Return ONLY JSON:
{{
  "document_type": "{doc_type}",
  "title": null,
  "date": null,
  "author": null,
  "summary": null,
  "key_points": [],
  "action_items": [],
  "missing_elements": []
}}

TEXT:
{content[:7000]}"""
            
            raw = query_llm(prompt, temperature=0.1)
            extracted = parse_llm_json(raw)
        
        # Estimate confidence
        non_null_fields = sum(
            1 for v in extracted.values()
            if v is not None and v != [] and v != ""
        )
        total_fields = len(extracted)
        confidence = non_null_fields / total_fields if total_fields > 0 else 0.0
        
        return {
            **state,
            "structured_data": extracted,
            "confidence_score": round(confidence, 2),
            "processing_steps": steps
        }
    
    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        return {
            **state,
            "errors": state["errors"] + [f"Extraction failed: {e}"],
            "processing_steps": steps
        }

def node_compliance_check(state: ProcessingState) -> ProcessingState:
    """Check extracted data against compliance rules."""
    steps = state["processing_steps"] + ["compliance_check"]
    
    if not state.get("structured_data"):
        return {**state, "processing_steps": steps}
    
    try:
        import json as json_module
        
        with open(config.compliance.rules_file) as f:
            rules_config = json_module.load(f)
        
        rules = rules_config.get("rules", [])
        auto_flag_keywords = rules_config.get("auto_flag_keywords", [])
        
        flags = []
        doc_type = state.get("structured_data", {}).get("document_type", "unknown").lower()
        content_str = (state.get("raw_content") or "")
        data_str_pretty = json_module.dumps(state["structured_data"], indent=2)
        content_excerpt = content_str[:5000]

        # --- Per-rule LLM verification (document-type-aware) ---
        for rule in rules:
            # Skip rules that don't apply to this document type
            applies_to = [t.lower() for t in rule.get("applies_to", [])]
            if applies_to and doc_type not in applies_to:
                flags.append({
                    "rule_id": rule["id"],
                    "category": rule["category"],
                    "description": rule["description"],
                    "severity": rule["severity"],
                    "status": "NOT_APPLICABLE",
                    "detail": f"Rule applies to {rule.get('applies_to')}, document is '{doc_type}'"
                })
                continue

            # Ask the LLM to verify if the requirement is genuinely satisfied
            verify_prompt = f"""You are a compliance checker. Answer ONLY with valid JSON, no other text.

RULE: {rule['description']}
REQUIREMENT SIGNALS: {', '.join(rule.get('check_for', []))}

DOCUMENT TYPE: {doc_type}
EXTRACTED DATA:
{data_str_pretty[:2000]}

DOCUMENT EXCERPT:
{content_excerpt}

Does this document genuinely satisfy the rule requirement above?
Respond ONLY with this JSON:
{{"satisfied": true/false, "confidence": "high/medium/low", "evidence": "quote or describe the exact text that satisfies it, or explain what is missing"}}"""

            raw_verify = query_llm(verify_prompt, temperature=0.0)
            result = parse_llm_json(raw_verify)

            satisfied = result.get("satisfied", False)
            evidence = result.get("evidence", "")
            check_confidence = result.get("confidence", "low")

            flags.append({
                "rule_id": rule["id"],
                "category": rule["category"],
                "description": rule["description"],
                "severity": rule["severity"],
                "status": "PRESENT" if satisfied else "MISSING",
                "detail": evidence,
                "check_confidence": check_confidence
            })

        # --- Auto-flag alert keywords (raw content only, not structured JSON) ---
        keyword_hits = [
            kw for kw in auto_flag_keywords
            if kw.lower() in content_str.lower()
        ]
        if keyword_hits:
            flags.append({
                "rule_id": "AUTO-KEYWORD",
                "category": "auto_detection",
                "description": "Alert keywords detected in document",
                "severity": "medium",
                "status": "FLAGGED",
                "detail": f"Keywords found: {', '.join(keyword_hits)}"
            })

        # --- LLM open-ended compliance review ---
        llm_compliance_prompt = f"""You are a compliance analyst reviewing a {doc_type} document.
Identify compliance concerns not already covered by standard rules.
Focus on: missing required fields, problematic clauses, legal risks, incomplete information.

EXTRACTED DATA:
{data_str_pretty[:3000]}

Return a JSON array of issues. If none, return [].
Each item must follow this exact schema:
{{"issue": "short title", "severity": "high/medium/low", "detail": "specific explanation", "recommendation": "what to do"}}
Return ONLY the JSON array, no other text."""

        llm_flags_raw = query_llm(llm_compliance_prompt, temperature=0.1)
        llm_flags = parse_llm_json(llm_flags_raw)
        if isinstance(llm_flags, list):
            for flag in llm_flags:
                flags.append({
                    "rule_id": "LLM-DETECTED",
                    "category": "ai_review",
                    "status": "FLAGGED",
                    "description": flag.get("issue") or flag.get("description") or "LLM-detected issue",
                    "severity": flag.get("severity", "medium"),
                    "detail": flag.get("detail") or flag.get("description") or flag.get("issue") or "",
                    "recommendation": flag.get("recommendation", ""),
                })
        
        return {**state, "compliance_flags": flags, "processing_steps": steps}
    
    except Exception as e:
        logger.error(f"Compliance check failed: {e}")
        return {
            **state,
            "errors": state["errors"] + [f"Compliance check failed: {e}"],
            "processing_steps": steps
        }

def node_quality_gate(state: ProcessingState) -> ProcessingState:
    """Decide if extraction quality is sufficient or needs retry."""
    steps = state["processing_steps"] + ["quality_gate"]
    
    confidence = state.get("confidence_score", 0)
    has_data = bool(state.get("structured_data"))
    parse_failed = state.get("structured_data", {}).get("parse_failed", False)
    
    needs_retry = (
        not has_data or 
        parse_failed or 
        (confidence < 0.3 and state.get("retry_count", 0) < 2)
    )
    
    logger.info(f"Quality gate: confidence={confidence:.2f}, retry={needs_retry}")
    return {**state, "processing_steps": steps}

def node_retry_extraction(state: ProcessingState) -> ProcessingState:
    """Retry with more explicit prompting."""
    steps = state["processing_steps"] + [f"retry_{state['retry_count']+1}"]
    logger.info(f"Retrying extraction (attempt {state['retry_count']+1})")
    
    # Simplify the extraction on retry — ask for less
    content = state.get("raw_content", "")[:4000]
    
    raw = query_llm(
        f"Extract ANY useful structured information from this text. "
        f"Return JSON with whatever fields make sense:\n\n{content}",
        temperature=0.3
    )
    
    extracted = parse_llm_json(raw)
    confidence = 0.4 if not extracted.get("parse_failed") else 0.1
    
    return {
        **state,
        "structured_data": extracted,
        "confidence_score": confidence,
        "retry_count": state["retry_count"] + 1,
        "processing_steps": steps
    }

# --- ROUTING ---

def route_quality_gate(state: ProcessingState) -> str:
    confidence = state.get("confidence_score", 0)
    parse_failed = state.get("structured_data", {}).get("parse_failed", False)
    retry_count = state.get("retry_count", 0)
    
    if (parse_failed or confidence < 0.3) and retry_count < 2:
        return "retry"
    return "compliance"

# --- BUILD GRAPH ---

def build_processing_graph():
    g = StateGraph(ProcessingState)
    
    g.add_node("load_content", node_load_content)
    g.add_node("classify_and_extract", node_classify_and_extract)
    g.add_node("quality_gate", node_quality_gate)
    g.add_node("retry_extraction", node_retry_extraction)
    g.add_node("compliance_check", node_compliance_check)
    
    g.set_entry_point("load_content")
    g.add_edge("load_content", "classify_and_extract")
    g.add_edge("classify_and_extract", "quality_gate")
    g.add_conditional_edges(
        "quality_gate",
        route_quality_gate,
        {"retry": "retry_extraction", "compliance": "compliance_check"}
    )
    g.add_edge("retry_extraction", "quality_gate")
    g.add_edge("compliance_check", END)
    
    return g.compile()

def process_file(ingested_file: IngestedFile) -> ProcessingState:
    """Main entry point — process a single ingested file."""
    graph = build_processing_graph()
    
    initial_state: ProcessingState = {
        "file": {
            "stored_path": str(ingested_file.stored_path),
            "file_type": ingested_file.file_type.value,
            "original_name": ingested_file.original_path.name,
            "file_id": ingested_file.file_id
        },
        "raw_content": "",
        "visual_data": None,
        "structured_data": {},
        "compliance_flags": [],
        "confidence_score": 0.0,
        "retry_count": 0,
        "errors": [],
        "processing_steps": []
    }
    
    return graph.invoke(initial_state)