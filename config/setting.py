from pathlib import Path
from dataclasses import dataclass, field
import json
import os


BASE_DIR  = Path(__file__).parent.parent

@dataclass
class ModelConfig:
    llm_model: str = "qwen2.5-coder:7b"
    vision_model: str = "llama3.2-vision"
    embedding_model: str = "nomic-embed-text"
    whisper_path: str = str(BASE_DIR/"whisper.cpp"/"main")
    whisper_model: str = str(BASE_DIR/"Whisper.cpp"/"models"/"ggml-large-v3.bin")
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2000

@dataclass
class PathConfig:
    uploads_dir: Path = BASE_DIR/"data"/"uploads"
    processed_dir: Path = BASE_DIR/"data"/"processed"
    reports_dir: Path = BASE_DIR/"data"/"reports"
    vector_db_dir: Path = BASE_DIR/"data"/"vector_db"
    logs_dir: Path = BASE_DIR/"logs"
    
    def __post_init__(self):
        for path in [self.uploads_dir, self.processed_dir,
                     self.reports_dir,self.vector_db_dir,self.logs_dir]:
            path.mkdir(parents=True, exist_ok=True)


@dataclass
class ComplianceConfig:
    # Ruleset loaded from JSON = customized per client
    rules_file: Path = BASE_DIR/"config"/"compliance_rules.json"
    
    # Supported file types
    image_extensions: set = field(default_factory=lambda:{
        ".jpg",".jpeg",".png",".webp",".bmp",".tiff"
    })
    audio_extensions: set = field(default_factory=lambda: {
        ".mp3", ".wav", ".m4a", ".ogg", ".flac"
    })
    document_extensions: set = field(default_factory=lambda: {
        ".pdf", ".txt", ".md", ".docx"
    })
    
    # Processing limits
    max_file_size_mb: int = 50
    max_audio_duration_minutes: int = 120
    image_max_dimension: int = 1024
    chunk_size_chars: int = 800
    chunk_overlap_chars: int = 100

@dataclass
class AppConfig:
    models: ModelConfig = field(default_factory=ModelConfig)
    paths: PathConfig = field(default_factory=PathConfig)
    compliance: ComplianceConfig= field(default_factory=ComplianceConfig)
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"


# Singleton -- import this everywhere
config = AppConfig()