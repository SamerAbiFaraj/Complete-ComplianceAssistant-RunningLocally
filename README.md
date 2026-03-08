# Local Compliance Assistant

**Privacy-first document compliance analysis — all processing happens on your device. No data leaves. No cloud. No dependencies.**

A powerful, privacy-preserving system for analyzing documents against compliance rules using local LLMs and vision models. Process contracts, inspection reports, meeting transcripts, and more—with complete control over your data.

---

## Table of Contents

- [Features](#features)
- [Project Structure](#project-structure)
- [System Architecture](#system-architecture)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage Guide](#usage-guide)
- [API Documentation](#api-documentation)
- [Development](#development)
- [Troubleshooting](#troubleshooting)

---

## Features

✅ **100% Private** — All processing happens locally. No data is sent to external services.

✅ **Multi-Format Support** — Process:
- Documents: PDF, DOCX, TXT, Markdown
- Images: JPG, PNG, WebP, BMP, TIFF
- Audio: MP3, WAV, M4A, OGG, FLAC

✅ **Intelligent Compliance Analysis** — Automatic extraction of structured data and evaluation against configurable compliance rules.

✅ **Three Operational Modes**:
1. Interactive terminal menu
2. REST API for web or system integrations
3. Automated folder watcher for background processing

✅ **Detailed Reporting** — Generate both JSON and Markdown reports with confidence scores, compliance status, and violation details.

✅ **Extensible Architecture** — Customize compliance rules, models, and processing pipelines without code changes.

---

## Project Structure

```
Compliance-Assistant/
├── config/
│   ├── compliance_rules.json      # Configurable compliance rules
│   └── setting.py                 # Application configuration
├── src/
│   ├── api/
│   │   ├── server.py              # FastAPI REST server
│   │   └── __init__.py
│   ├── ingestion/
│   │   ├── intake.py              # File ingestion & type detection
│   │   └── __init__.py
│   ├── processing/
│   │   ├── engine.py              # Main processing pipeline (LLM + Vision)
│   │   └── __init__.py
│   ├── storage/
│   │   ├── report_generator.py    # JSON & Markdown report generation
│   │   └── __init__.py
│   └── ui/
│       ├── terminal.py            # Interactive CLI menu
│       ├── watcher.py             # Folder monitoring
│       └── __init__.py
├── data/
│   ├── uploads/                   # Temporary file storage
│   ├── processed/                 # Processed files & metadata
│   ├── reports/                   # Generated compliance reports
│   └── vector_db/                 # Embeddings & vector index
├── logs/                          # Application logs
├── tests/                         # Unit & integration tests
└── README.md
```

---

## System Architecture

### Data Flow

```
Input File
    ↓
[Ingestion] → File type detection, hashing, storage
    ↓
[Processing Pipeline]
    ├→ Text Extraction (PDF/DOCX with PyMuPDF)
    ├→ Image Analysis (Llama 3.2-Vision)
    ├→ Audio Transcription (Whisper.cpp)
    ├→ Structured Data Extraction (Qwen LLM)
    └→ Compliance Evaluation (Rule matching + LLM verification)
    ↓
[Report Generation] → JSON + Markdown reports
    ↓
Output (Reports, Logs, Audit Trail)
```

### Component Responsibilities

| Module | Responsibility |
|--------|-----------------|
| **Ingestion** | File validation, type detection, storage management, deduplication |
| **Processing** | Content extraction, LLM analysis, compliance rule evaluation |
| **Storage** | Report generation, JSON/Markdown formatting, metadata persistence |
| **API** | HTTP endpoints, job queuing, file upload handling, CORS support |
| **UI** | Interactive menus, terminal styling, real-time progress tracking |
| **Watcher** | Folder monitoring, automatic triggering, batch processing |

---

## Installation

### Prerequisites

- **Python 3.10+**
- **Ollama** with models downloaded:
  - `qwen2.5-coder:7b` (main LLM for analysis)
  - `llama3.2-vision` (vision model for image analysis)
  - `nomic-embed-text` (embeddings)
- **Whisper.cpp** (optional, for audio transcription)
- **System RAM**: 16GB+ recommended (depending on model sizes)

### Step 1: Clone or Extract the Repository

```bash
cd /path/to/Compliance-Assistant
```

### Step 2: Create Virtual Environment

```bash
# Using venv
python -m venv venv

# Activate (Linux/macOS)
source venv/bin/activate

# Activate (Windows)
venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install fastapi uvicorn ollama langgraph pymupdf pillow pydantic rich python-dotenv
```

Or from a requirements file (if available):
```bash
pip install -r requirements.txt
```

### Step 4: Verify Ollama Models

```bash
# Check installed models
ollama list

# Pull required models if missing
ollama pull qwen2.5-coder:7b
ollama pull llama3.2-vision
ollama pull nomic-embed-text
```

### Step 5: Verify Directory Structure

The application will automatically create required directories:
```bash
# Ensure these exist (created on first run)
mkdir -p data/uploads
mkdir -p data/processed
mkdir -p data/reports
mkdir -p data/vector_db
mkdir -p logs
```

### Step 6: Configure Application (Optional)

Edit `config/setting.py` to customize:
- Model names and parameters
- API host/port
- File size limits
- Processing timeouts
- Log levels

Edit `config/compliance_rules.json` to add/modify compliance rules for your use case.

### Step 7: Verify Installation

```bash
# Test imports
python -c "from src.ingestion.intake import FileIngestionManager; print('✓ Installation successful')"
```

---

## Configuration

### Model Configuration (`config/setting.py`)

```python
ModelConfig:
- llm_model: "qwen2.5-coder:7b"           # Main LLM for analysis
- vision_model: "llama3.2-vision"         # Vision model for images
- embedding_model: "nomic-embed-text"     # Embedding model
- llm_temperature: 0.1                    # Low temperature for consistency
- llm_max_tokens: 2000                    # Output length limit
```

### Path Configuration

The application manages these directories automatically:
- `data/uploads/` — Temporary file staging
- `data/processed/` — Processed files and metadata
- `data/reports/` — Generated JSON/Markdown reports
- `data/vector_db/` — Vector embeddings
- `logs/` — Application logs

### Compliance Rules (`config/compliance_rules.json`)

Rules are loaded on startup. Each rule includes:
- `id` — Unique identifier
- `category` — Type of rule (documentation, safety, etc.)
- `description` — What to check
- `check_for` — Keywords/patterns to search
- `severity` — "high" or "medium"
- `applies_to` — Document types this rule applies to

Example rule:
```json
{
  "id": "RULE-001",
  "category": "documentation",
  "description": "All contracts must specify governing jurisdiction",
  "check_for": ["governing law", "jurisdiction", "venue"],
  "severity": "high",
  "applies_to": ["contract"]
}
```

---

## Usage Guide

### Step 8: Run the Complete System

Three ways to use the finished product:

#### **Method 1: Interactive Terminal Menu**

Best for: One-off document analysis, manual testing, ad-hoc compliance checks.

```bash
# Start the interactive CLI
python -m src.ui.terminal
```

Features:
- Browse and select files
- View real-time processing progress
- Display results with color-coded compliance status
- Save reports automatically

#### **Method 2: REST API Server**

Best for: Web UI integration, automated systems, third-party integrations.

```bash
# Start the REST API server on http://127.0.0.1:8000
python -m src.api.server
```

Then open **http://127.0.0.1:8000/docs** for the auto-generated API documentation (Swagger UI).

**Main Endpoints:**
- `POST /upload` — Upload a file for processing
- `GET /job/{job_id}` — Check processing status
- `GET /job/{job_id}/report` — Download completed report
- `GET /jobs` — List all processing jobs
- `GET /batch-summary` — Get summary statistics

**Example: Upload and Process**
```bash
# Upload a file
curl -X POST "http://127.0.0.1:8000/upload" \
  -F "file=@/path/to/document.pdf"

# Response: {"job_id": "abc123def456..."}

# Check status
curl "http://127.0.0.1:8000/job/abc123def456/status"

# Download report when complete
curl "http://127.0.0.1:8000/job/abc123def456/report" -o report.json
```

#### **Method 3: Folder Watcher — Fully Automated**

Best for: Batch processing, continuous monitoring, drop-and-run workflows.

```bash
# Start the folder watcher
python -m src.ui.watcher ./inbox

# Drop files in ./inbox, reports appear in ./data/reports/
```

How it works:
1. Monitor a folder for new files
2. Automatically ingest and process new files
3. Generate reports in `data/reports/`
4. Log all activities

---

### One-Off Processing from Command Line

For scripting or CI/CD pipelines:

```python
python << 'EOF'
from src.ingestion.intake import FileIngestionManager
from src.processing.engine import process_file
from src.storage.report_generator import generate_report

# Initialize manager
manager = FileIngestionManager()

# Ingest a file
ingested_file = manager.ingest('path/to/your/file.pdf')

# Process it
processing_result = process_file(ingested_file)

# Generate report
report = generate_report(processing_result)

# Print results
print(f"Status: {report['compliance']['overall_status']}")
print(f"Confidence: {report['compliance']['confidence_score']:.0%}")
print(f"Report ID: {report['report_id']}")
EOF
```

---

## API Documentation

The API is self-documenting via OpenAPI/Swagger. Start the server and visit **http://127.0.0.1:8000/docs**.

### Key Request/Response Models

**ProcessingJob** (response model):
```json
{
  "job_id": "string (unique identifier)",
  "status": "pending|processing|complete|failed",
  "file_name": "string",
  "created_at": "ISO 8601 timestamp",
  "result": {
    "overall_status": "PASS|FAIL|REVIEW",
    "confidence": 0.0-1.0,
    "high_severity_count": 0,
    "medium_severity_count": 0
  },
  "error": "string (if failed)"
}
```

**Report Structure** (JSON):
```json
{
  "report_id": "file_hash_timestamp",
  "generated_at": "ISO 8601",
  "file": {
    "file_id": "hash",
    "original_name": "document.pdf",
    "size_bytes": 1024000,
    "file_type": "document"
  },
  "extracted_data": {
    "title": "...",
    "key_entities": [],
    "summary": "..."
  },
  "compliance": {
    "overall_status": "PASS|FAIL|REVIEW",
    "total_checks": 5,
    "passed": 4,
    "high_severity_issues": 0,
    "medium_severity_issues": 1,
    "flags": [
      {
        "rule_id": "RULE-001",
        "status": "PRESENT|MISSING|UNCLEAR",
        "severity": "high|medium",
        "description": "...",
        "evidence": "..."
      }
    ]
  }
}
```

---

## Development

### Project Structure for Developers

- **Entry points**: `src/ui/terminal.py`, `src/api/server.py`, `src/ui/watcher.py`
- **Core pipeline**: Follow the data flow in `src/processing/engine.py`
- **File handling**: See `src/ingestion/intake.py` for file type detection
- **Extensibility**: Add new rules to `compliance_rules.json` without code changes

### Adding a New Compliance Rule

Edit `config/compliance_rules.json`:

```json
{
  "id": "RULE-NEW",
  "category": "my_category",
  "description": "What this rule checks",
  "check_for": ["keyword1", "keyword2"],
  "severity": "high",
  "applies_to": ["document_type"]
}
```

Rules are evaluated automatically in the processing pipeline.

### Customizing the Processing Pipeline

Edit `src/processing/engine.py` to:
- Add new extraction steps
- Modify LLM prompts
- Integrate additional models
- Change the LangGraph workflow

### Testing

```bash
# Run tests (if available)
python -m pytest tests/

# Test a single component
pytest tests/test_ingestion.py -v
```

---

## Troubleshooting

### Common Issues

#### 1. **"ModuleNotFoundError: No module named 'ollama'"**
```bash
pip install ollama
```

#### 2. **"Connection refused" when starting API**
- Make sure Ollama daemon is running: `ollama serve`
- Check port 8000 is available: `netstat -an | grep 8000`
- Change port in `config/setting.py` if needed

#### 3. **"File type not supported"**
- Check supported extensions in `config/setting.py` → `ComplianceConfig`
- Add new extensions or install required libraries (e.g., `python-pptx` for PowerPoint)

#### 4. **Slow Processing**
- Reduce `llm_max_tokens` in config (trades detail for speed)
- Use a smaller LLM model (e.g., `mistral:7b` instead of `qwen2.5-coder:7b`)
- Check system RAM usage and available disk space

#### 5. **Reports Not Generated**
- Check `data/reports/` directory permissions
- Review logs in `logs/` directory
- Verify compliance rules in `compliance_rules.json` are valid JSON

#### 6. **API Server Won't Start**
```bash
# Check for multiple instances
lsof -i :8000  # macOS/Linux
netstat -ano | findstr :8000  # Windows

# Kill existing process if needed
kill -9 <PID>  # macOS/Linux
taskkill /PID <PID> /F  # Windows
```

### Viewing Logs

Application logs are saved to `logs/` directory. View recent activity:

```bash
# Latest 50 lines
tail -50 logs/app.log

# All logs for a specific date
cat logs/app.log | grep "2026-03-08"
```

### Debug Mode

Enable verbose logging by editing `config/setting.py`:
```python
AppConfig:
  log_level: "DEBUG"  # Instead of "INFO"
```

---

## Performance Tips

1. **Optimize for Speed** — Use smaller models:
   ```python
   # In config/setting.py
   llm_model: "mistral:7b"  # Faster than qwen2.5-coder:7b
   llm_max_tokens: 800      # Reduce output length
   ```

2. **Optimize for Accuracy** — Use larger models or ensemble approaches:
   ```python
   llm_model: "neural-chat:7b"  # Better reasoning
   llm_temperature: 0.3         # More creative responses
   ```

3. **Batch Processing** — Use the watcher for efficient multi-file processing:
   ```bash
   python -m src.ui.watcher ./inbox
   ```

4. **Monitor Resources**:
   - Keep task manager open to monitor CPU/RAM
   - Each LLM inference uses ~8GB RAM (varies by model)

---

## License

[Your License Here]

## Support

For issues, questions, or contributions:
- Check the Troubleshooting section above
- Review application logs in `logs/`
- Verify all dependencies are installed
- Ensure Ollama models are downloaded

---

## Version History

**v1.1.0** (Current)
- Full API with job tracking
- Folder watcher for automation
- Markdown report generation
- Customizable compliance rules

**v1.0.0**
- Initial release
- Terminal UI
- Basic compliance checking

