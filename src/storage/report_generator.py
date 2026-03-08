import json
from pathlib import Path
from datetime import datetime
from config.setting import config

def generate_report(processing_state: dict, output_format:str = "both")-> dict:
    """Generate JSON and Markdown reports from processing state."""
    
    file_info = processing_state["file"]
    structured = processing_state.get("structured_data",{})
    flags = processing_state.get("compliance_flags",[])
    confidence = processing_state.get("confidence_score",0)
    errors = processing_state.get("errors",[])
    steps = processing_state.get("processing_steps",[])
    
    timestamp = datetime.now()
    report_id = f"{file_info['file_id']}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
    
    # Compliance summary
    high_severity = [f for f in flags if f.get("severity") == "high" and f.get("status") != "PRESENT"]
    medium_severity = [f for f in flags if f.get("severity") == "medium" and f.get("status") != "PRESENT"]
    passed_checks = [ f for f in flags if f.get("status") == "PRESENT"]
    
    overall_status = "PASS"
    if high_severity:
        overall_status = "FAIL"
    elif medium_severity:
        overall_status = "REVIEW"
        
    
    # Full JSON report
    json_report = {
        "report_id": report_id,
        "generated_at": timestamp.isoformat(),
        "file": file_info,
        "processing": {
            "steps_completed": steps,
            "confidence_score": confidence,
            "errors": errors
        },
        "extracted_data": structured,
        "compliance": {
            "overall_status": overall_status,
            "total_checks": len(flags),
            "passed": len(passed_checks),
            "high_severity_issues": len(high_severity),
            "medium_severity_issues": len(medium_severity),
            "flags": flags
        }
    }
    
    # Human-readable Markdown report
    md_lines = [
        f"# Compliance Report",
        f"**File:**{file_info['original_name']}",
        f"**Generated:** {timestamp.strftime('%Y-%m-%d %H:%M')}",
        f"**Report ID:** {report_id}",
        f"\n---\n",
        f"## Overall Status: {_status_badge(overall_status)}",
        f"\n| Metric | Value |",
        f"|----------|----------|",
        f"| Confidence Score | {confidence: .0%} |",
        f"| Checks Passed | {len(passed_checks)}/{len(flags)} |",
        f"| High Severity Issues | {len(high_severity)} |",
        f"| Medium Severity Issues | {len(medium_severity)} |"
    ]
    
    # Extracted data section
    md_lines.append(f"\n## Extracted Information")
    doc_type = structured.get("document_type", "document").replace("_"," ").title()
    md_lines.append(f"**Document Type:** {doc_type}")
    
    for key, value in structured.items():
        if key in ("document_type", "parse_failed", "raw_text"):
            continue
        if value is None or value == [] or value == "":
            continue
        
        label = key.replace("_"," ").title()
        if isinstance(value, list):
            if value:
                md_lines.append(f"\n**{label}:**")
                for item in value:
                    if isinstance(item, dict):
                        md_lines.append(f"- {json.dumps(item)}")
                    else:
                        md_lines.append(f"- {item}")
            else:
                md_lines.append(f"\n**{label}:** {value}")
        
    
    # Issues section
    if high_severity or medium_severity:
        md_lines.append(f"\n## ⚠️ Issues Requiring Attention")
        
        for flag in high_severity:
            md_lines.append(f"\n### 🔴 HIGH: {flag.get('description', 'Unknown issue')}")
            md_lines.append(f"**Rule:** {flag.get('rule_id', 'N/A')}  |  **Category:** {flag.get('category', 'N/A')}")
            md_lines.append(f"**Detail:** {flag.get('detail', '')}")
            if flag.get('recommendation'):
                md_lines.append(f"**Action:** {flag['recommendation']}")
                
        
        for flag in medium_severity:
            md_lines.append(f"\n### 🟡 MEDIUM: {flag.get('description', 'Unknown issue')}")
            md_lines.append(f"**Rule:** {flag.get('rule_id', 'N/A')}  |  **Category:** {flag.get('category', 'N/A')}")
            md_lines.append(f"**Detail:** {flag.get('detail', '')}")
            
    
    if passed_checks:
        md_lines.append(f"\n## ✅ Passed Checks")
        for flag in passed_checks:
            md_lines.append(f"- {flag['description']}")
    
    if errors:
        md_lines.append(f"\n## Processing Errors")
        for err in errors:
            md_lines.append(f"- `{err}`")
    
    md_report = "\n".join(md_lines)
    
    # Save both formats
    json_path = config.paths.reports_dir/f"{report_id}.json"
    md_path = config.paths.reports_dir/f"{report_id}.md"
    
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_report,f, indent=2)
    
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_report)
        
    
    return {
        "report_id": report_id,
        "json_path": str(json_path),
        "md_path": str(md_path),
        "overall_status": overall_status,
        "high_severity_count": len(high_severity),
        "confidence": confidence
        }

def _status_badge(status: str) -> str:
    badges = {
        "PASS": "✅ PASS",
        "REVIEW": "🟡 NEEDS REVIEW",
        "FAIL": "🔴 FAIL — ACTION REQUIRED"
    }
    return badges.get(status, status)


def generate_batch_summary(report_results: list[dict]) ->str:
    """Generate a one-page summary of all reports in a batch"""
    timestamp = datetime.now()
    total = len(report_results)
    passed = sum(1 for r in report_results if r["overall_status"] == "PASS")
    review = sum(1 for r in report_results if r["overall_status"] == "REVIEW")
    failed = sum(1 for r in report_results if r["overall_status"] == "FAIL")
    
    lines = [
        f"# Batch Compliance Summary",
        f"*Generated: {timestamp.strftime('%Y-%m-%d %H:%M')}*\n",
        f"## Overview",
        f"| Status | Count | % |",
        f"|--------|-------|---|",
        f"| ✅ Pass | {passed} | {passed/total:.0%} |",
        f"| 🟡 Review | {review} | {review/total:.0%} |",
        f"| 🔴 Fail | {failed} | {failed/total:.0%} |",
        f"| **Total** | **{total}** | |",
        f"\n## File Results"   
    ]
    
    for r in sorted(report_results, key=lambda x: x["overall_status"]):
        status_icon = {"PASS": "✅", "REVIEW": "🟡", "FAIL": "🔴"}.get(r["overall_status"], "❓")
        lines.append(
            f"- {status_icon} **{r.get('filename', r['report_id'])}** — "
            f"Confidence: {r['confidence']:.0%}, "
            f"Issues: {r['high_severity_count']} high severity"
        )
    
    summary_path = config.paths.reports_dir / f"batch_summary_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
    content = "\n".join(lines)
    summary_path.write_text(content)
    
    return str(summary_path)