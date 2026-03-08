import hashlib
import shutil
import logging
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from config.setting import config

logger = logging.getLogger(__name__)

class FileType(Enum):
    IMAGE = "image"
    AUDIO = "audio"
    DOCUMENT = "document"
    UNKNOWN = "unknown"
    

class ProcessingStatus(Enum):
    PENDING = "pending" 
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class IngestedFile:
    original_path: Path
    stored_path: Path
    file_type: FileType
    file_hash: str
    size_bytes: int
    ingested_at: datetime
    status: ProcessingStatus = ProcessingStatus.PENDING
    error_message: Optional[str] = None
    processing_result: Optional[dict] = None
    
    @property
    def file_id(self) -> str:
        return self.file_hash[:12]
    
    def to_dict(self) -> dict:
        return{
            "file_id": self.file_id,
            "original_name": self.original_path.name,
            "stored_path": str(self.stored_path),
            "file_type": self.file_type.value,
            "size_bytes": self.size_bytes,
            "ingested_at": self.ingested_at.isoformat(),
            "status": self.status.value,
            "error": self.error_message            
        }

class FileIngestionManager:
    def __init__(self):
        self.registry: dict[str, IngestedFile] = {}
        self._load_registry()
    
    def _get_file_type(self, path:Path) -> FileType:
        ext = path.suffix.lower()
        if ext in config.compliance.image_extensions:
            return FileType.IMAGE
        elif ext in config.compliance.audio_extensions:
            return FileType.AUDIO
        elif ext in config.compliance.document_extensions:
            return FileType.DOCUMENT
        return FileType.UNKNOWN
    
    def _compute_hash(self, path: Path) -> str:
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                sha256.update(chunk)
        return sha256.hexdigest()
    
    def _validate_file(self, path: Path) -> tuple[bool, str]:
        if not path.exists():
            return False, "File does not exist"
        
        size_mb = path.stat().st_size/(1024 * 1024)
        if size_mb > config.compliance.max_file_size_mb:
            return False, f"File to large: {size_mb:.1f}MB (max {config.compliance.max_file_size_mb}MB)"
        
        if self._get_file_type(path) == FileType.UNKNOWN:
            return False, f"Unsupported file type: {path.suffix}"
        
        return True, ""
    
    def ingest(self, source_path: str | Path) -> IngestedFile:
        path = Path(source_path)
        
        valid, error = self._validate_file(path)
        if not valid:
            raise ValueError(f"Validation failed: {error}")
        
        file_hash = self._compute_hash(path)
        
        # Check for duplicates
        if file_hash in self.registry:
            logger.info(f"Duplicate file detected: {path.name}")
            return self.registry[file_hash]
        
        # Copy to managed uploads directory
        stored_path = config.paths.uploads_dir/f"{file_hash[:12]}_{path.name}"
        shutil.copy2(path, stored_path)
        
        ingested = IngestedFile(
            original_path=path,
            stored_path=stored_path,
            file_type=self._get_file_type(path),
            file_hash=file_hash,
            size_bytes=path.stat().st_size,
            ingested_at=datetime.now()
        )
        
        self.registry[file_hash] = ingested
        self._save_registry()
        
        logger.info(f"Ingested {path.name} ({ingested.file_type.value}, {ingested.file_id})")
        return ingested
    
    def ingest_folder(self, folder: str | Path) -> list[IngestedFile]:
        folder_path = Path(folder)
        results = []
        
        for path in sorted(folder_path.iterdir()):
            if path.is_file():
                try:
                    result = self.ingest(path)
                    results.append(result)
                except ValueError as e:
                    logger.warning(f"Skipped {path.name}: {e}")
        
        logger.info(f"Ingested {len(results)} files from {folder}")
        return results

    def get_pending(self) -> list[IngestedFile]:
        return [f for f in self.registry.values() if f.status == ProcessingStatus.PENDING]
    
    def _save_registry(self):
        import json
        registry_path = config.paths.processed_dir/"registry.json"
        data = {k: v.to_dict() for k, v in self.registry.items()}
        with open(registry_path, "w") as f:
            json.dump(data, f, indent=2)
            
    def _load_registry(self):
        registry_path = config.paths.processed_dir/"registry.json"
        if registry_path.exists():
            import json
            with open(registry_path) as f:
                data = json.load(f)
            for file_hash, file_data in data.items():
                self.registry[file_hash] = IngestedFile(
                    original_path=Path(file_data["original_name"]),
                    stored_path=config.paths.uploads_dir / f"{file_hash[:12]}_{file_data['original_name']}",
                    file_type=FileType(file_data["file_type"]),
                    file_hash=file_hash,
                    size_bytes=file_data["size_bytes"],
                    ingested_at=datetime.fromisoformat(file_data["ingested_at"])
                )
            logger.info(f"Loaded {len(data)} entries from registry")