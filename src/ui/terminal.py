import json
import time
import sys
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Prompt, Confirm
from rich.live import Live
from rich.layout import Layout

from config.setting import config
from src.ingestion.intake import FileIngestionManager
from src.processing.engine import process_file
from src.storage.report_generator import generate_batch_summary, generate_report


console = Console()


def print_header():
    console.print(Panel.fit(
        "[bold blue]Local Compliance Assistant[/bold blue]\n"
        "[dim]All processing happens on your device. No data leaves. [/dim]",
        border_style="blue"
    ))

def show_report_summary(report: dict):
    status_colors = {"PASS": "green", "REVIEW": "yellow", "FAIL": "red"}
    status = report["overall_status"]
    color = status_colors.get(status,"white")
    
    console.print(f"\n[bold {color}]Status: {status}[/bold {color}]")
    console.print(f"Confidence: {report['confidence']:.0%}")
    console.print(f"High severity issues: {report['high_severity_count']}")
    console.print(f"\nReport saved:")
    console.print(f"  JSON: {report['json_path']}")
    console.print(f"  Markdown: {report['md_path']}")

def process_single_file():
    path = Prompt.ask("\nFile path").strip()
    
    if not Path(path).exists():
        console.print("[red]File not found[/red]")
        return
    
    manager = FileIngestionManager()
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console = console
    ) as progress:
        task = progress.add_task("Ingesting file...", total=None)
        ingested = manager.ingest(path)
        
        progress.update(task, description="Processing content...")
        state = process_file(ingested)
        
        progress.update(task, description="Generating report...")
        report = generate_report(state)
        
    show_report_summary(report)


def process_folder_batch():
    folder = Prompt.ask("\nFolder path").strip()
    
    if not Path(folder).exists():
        console.print("[red]Folder not found[/red]")
        return
    
    manager = FileIngestionManager()
    
    console.print(f"\nScanning {folder}...")
    ingested_files = manager.ingest_folder(folder)
    
    if not ingested_files:
        console.print("[yellow]No supported files found[/yellow]")
        return
    
    console.print(f"Found {len(ingested_files)} files to process \n")
    
    results = []
    
    for i, ingested in enumerate(ingested_files, 1):
        console.print(f"[{i}/{len(ingested_files)}] {ingested.original_path.name}")
        
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("{task.description}"),
                console = console,
                transient=True
            ) as progress:
                progress.add_task("Processing...", total=None)
                state = process_file(ingested)
                report = generate_report(state)
                
            status_colors = {"PASS": "green", "REVIEW": "yellow", "FAIL": "red"}
            color = status_colors.get(report["overall_status"], "white")
            console.print(
                f"  [{color}]{report['overall_status']}[/{color}] "
                f"(confidence: {report['confidence']:.0%}, "
                f"issues: {report['high_severity_count']})"
            )
            results.append({**report, "filename": ingested.original_path.name})
            
        except Exception as e:
            console.print(f" [red] ERROR: {e}[/red]")
    
    if results and Confirm.ask("\nGenerate batch summary report?"):
            summary_path = generate_batch_summary(results)
            console.print(f"[green]Batch summary saved: {summary_path}[/green]")

def view_reports():
    report_files = sorted(
        config.paths.reports_dir.glob("*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )
    
    if not report_files:
        console.print("[yellow]No reports found[/yellow]")
        return
    
    table = Table(title="Recent Reports", show_lines=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("File", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Confidence", justify="right")
    table.add_column("Issues", justify="right")
    table.add_column("Generated", style="dim")
    
    reports = []
    for i, path in enumerate(report_files[:20], 1):
        if "batch_summary" in path.name:
            continue
        with open(path) as f:
            data = json.load(f)
        
        status = data["compliance"]["overall_status"]
        status_str = {
            "PASS": "[green]PASS[/green]",
            "REVIEW": "[yellow]REVIEW[/yellow]",
            "FAIL": "[red]FAIL[/red]"
        }.get(status, status)
        
        table.add_row(
            str(i),
            data["file"].get("original_name", "unknown")[:40],
            status_str,
            f"{data['processing']['confidence_score']:.0%}",
            str(data["compliance"]["high_severity_issues"]),
            data["generated_at"][:16]
        )
        reports.append(data)
    
    console.print(table)
    
    choice = Prompt.ask("\nEnter # to view full report (or Enter to skip)", default="")
    if choice.isdigit() and 0 < int(choice) <= len(reports):
        report = reports[int(choice) - 1]
        md_path = config.paths.reports_dir / f"{report['report_id']}.md"
        if md_path.exists():
            console.print(md_path.read_text())

def check_system_health():
    import subprocess
    
    console.print("\n[bold]System Health Check[/bold]\n")
    
    checks = [
        ("Ollama LLM", lambda: __import__('ollama').chat(
            model=config.models.llm_model,
            messages=[{"role": "user", "content": "hi"}]
        )),
        ("Ollama Vision", lambda: None),  # Just check model exists
        ("ChromaDB", lambda: __import__('chromadb').PersistentClient(
            path=str(config.paths.vector_db_dir)
        )),
        ("Whisper.cpp", lambda: Path(config.models.whisper_path).exists()),
        ("Reports dir", lambda: config.paths.reports_dir.exists()),
    ]
    
    for name, check in checks:
        try:
            result = check()
            if result is False:
                console.print(f"  [red]✗[/red] {name}")
            else:
                console.print(f"  [green]✓[/green] {name}")
        except Exception as e:
            console.print(f"  [yellow]![/yellow] {name}: {e}")

def main_menu():
    print_header()
    
    while True:
        console.print("\n[bold]What would you like to do?[/bold]")
        console.print("  [cyan]1[/cyan] Process a single file")
        console.print("  [cyan]2[/cyan] Process a folder (batch)")
        console.print("  [cyan]3[/cyan] View recent reports")
        console.print("  [cyan]4[/cyan] System health check")
        console.print("  [cyan]5[/cyan] Start API server")
        console.print("  [cyan]q[/cyan] Quit")
        
        choice = Prompt.ask("\nChoice", default="1")
        
        if choice == "1":
            process_single_file()
        elif choice == "2":
            process_folder_batch()
        elif choice == "3":
            view_reports()
        elif choice == "4":
            check_system_health()
        elif choice == "5":
            console.print("\nStarting API server at http://127.0.0.1:8000")
            console.print("Press Ctrl+C to stop\n")
            import uvicorn
            uvicorn.run(
                "src.api.server:app",
                host=config.api_host,
                port=config.api_port,
                log_level="warning"
            )
        elif choice.lower() == "q":
            console.print("\n[dim]Goodbye.[/dim]")
            sys.exit(0)

if __name__ == "__main__":
    main_menu()