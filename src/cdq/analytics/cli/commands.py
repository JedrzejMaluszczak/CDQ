import logging

import typer
from rich.console import Console
from rich.table import Table

import cdq.infra.airflow as backend

logger = logging.getLogger(__name__)
console = Console()

analytics_app = typer.Typer(name="analytics")


@analytics_app.command("report-generate")
def report_generate(
    report_id: str = typer.Argument(..., help="Report ID to generate"),
    format: str = typer.Option(
        "xlsx", "--format", "-f", help="Output format (xlsx or csv)"
    ),
    title: str = typer.Option("Report", "--title", "-t", help="Report title"),
    storage_id: str = typer.Option("storage_one", "--storage", "-s", help="Storage ID"),
):
    """
    Generate a report with the specified parameters.

    Example:
        cdq-python analytics report-generate DUMP_REPORT --format xlsx --title="My Report" --storage storage_one
    """
    try:

        if format not in ["xlsx", "csv"]:
            console.print(
                f"[red]Error: Format must be 'xlsx' or 'csv', got '{format}'[/red]"
            )
            raise typer.Exit(code=1)

        console.print(f"[cyan]Generating report '{report_id}'...[/cyan]")
        job_id = backend.run_job(
            {
                "report_id": report_id,
                "storage_id": storage_id,
                "title": title,
                "format": format,
            }
        )
    except Exception as e:
        logger.exception("Failed to generate report")
        console.print(f"[red]Error generating report: {str(e)}[/red]")
        raise typer.Exit(code=1)

    get_job_details(job_id)


@analytics_app.command("job-details")
def get_job_details(
    job_id: str = typer.Argument(..., help="Job id"),
):
    """
    Get job details

    Example:
        cdq-python analytics job-details JOB_ID
    """
    # NOTE: The command doesn’t work correctly because cdq.infra.airflow.backend
    # only mocks Airflow’s behavior and doesn’t persist data.
    try:
        resp_status, details = backend.fetch_reporting_job(job_id)
        if resp_status != 200 or not details:
            raise RuntimeError(f"Job not found, job_id: {job_id}")

        status = details["job"]["details"]["status"]
        context = details["job"]["details"]["context"]

        console.print(f"[magenta]JOB ID: {job_id}[/magenta]")
        if status == "FINISHED":
            console.print(f"[green]✓ Report generated successfully![/green]")
            console.print(f"[bold]Status: {status}[/bold]")
            console.print(f"[dim]Context: {context}[/dim]")
        else:
            console.print(f"[yellow]Report status: {status}[/yellow]")
            console.print(f"[dim]Context: {context}[/dim]")

    except Exception as e:
        logger.exception("Failed to fetch job")
        console.print(f"[red]Error fetching job: {str(e)}[/red]")
        raise typer.Exit(code=1)


@analytics_app.command("list-reports")
def list_reports():
    """
    List all available reports.
    cdq-python analytics list-reports
    """
    try:
        from cdq.analytics.resources.reports import reports

        table = Table(title="Available Reports")
        table.add_column("Report ID", style="cyan")
        table.add_column("Source", style="magenta")

        for report_id, report_info in reports.items():
            source_path = (
                report_info.source.classpath
                if hasattr(report_info.source, "classpath")
                else str(report_info.source)
            )
            table.add_row(report_id, source_path)

        console.print(table)

    except Exception as e:
        logger.exception("Failed to list reports")
        console.print(f"[red]Error: {str(e)}[/red]")
        raise typer.Exit(code=1)
