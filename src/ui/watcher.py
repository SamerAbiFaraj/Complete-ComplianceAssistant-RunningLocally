import time
import logging
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent
from rich.console import Console

from config.setting import config
from src.ingestion.intake import FileIngestionManager
from src.processing.engine import process_file
from src.storage.report_generator import generate_report

logger = logging.getLogger(__name__)
console = Console()


ALL_SUPPORTED = (
    config.compliance.image_extensions | 
    config.compliance.audio_extensions |
    config.compliance.document_extensions
)


class ComplianceWatcher(FileSystemEventHandler):
    def __init__(self, watch_dir: str, output_dir:str =None):
        self.watch_dir = Path(watch_dir)
        self.manager = FileIngestionManager()
        self._processing = set() # Track in-flight files
    
    def on_created(self, event: FileCreatedEvent):
        if event.is_directory:
            return
        
        path = Path(event.src_path)
        
        if path.suffix.lower() not in ALL_SUPPORTED:
            return
        
        if str(path) in self._processing:
            return
        
        # Wait briefly - file might still be coping
        time.sleep(1.5)
        
        if not path.exists() or path.stat().st_size == 0:
            return
        
        self._processing.add(str(path))
        
        try:
            console.print(f"\n[cyan]New file detected:[/cyan] {path.name}")
            
            ingested = self.manager.ingest(path)
            state = process_file(ingested)
            report = generate_report(state)
            
            status_colors = {"PASS": "green", "REVIEW": "yellow", "FAIL": "red"}
            color = status_colors.get(report["overall_status"], "white")

            console.print(
                f"[bold {color}]{report['overall_status']}[/bold {color}] "
                f"— {path.name} "
                f"(confidence: {report['confidence']:.0%})"
            )
            
            if report["high_severity_count"] > 0:
                console.print(
                    f"  [red]⚠ {report['high_severity_count']} high severity "
                    f"issue(s) — see {report['md_path']}[/red]"
                )
        
        except Exception as e:
            console.print(f"[red]Failed to process {path.name}: {e}[/red]")
            logger.error(f"Processing failed for {path}: {e}")
        
        finally:
            self._processing.discard(str(path))

def start_watcher(watch_dir: str):
    watch_path = Path(watch_dir)
    watch_path.mkdir(parents=True, exist_ok=True)
    
    console.print(f"[bold green]Watching:[/bold green] {watch_path}")
    console.print(f"[dim]Drop files into this folder to process them automatically.[/dim]")
    console.print(f"[dim]Reports saved to: {config.paths.reports_dir}[/dim]")
    console.print("\nPress Ctrl+C to stop\n")
    
    handler = ComplianceWatcher(watch_dir)
    observer = Observer()
    observer.schedule(handler, str(watch_path), recursive=False)
    observer.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        console.print("\n[dim]Watcher stopped.[/dim]")
    
    observer.join()

if __name__ == "__main__":
    import sys
    folder = sys.argv[1] if len(sys.argv) > 1 else "./inbox"
    start_watcher(folder)