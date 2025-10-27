import os

import typer

if not os.getenv("CDQ__CORE__NODE") and os.path.exists(".env"):
    os.environ["CDQ__CORE__NODE"] = ".env"

from cdq.analytics.cli.commands import analytics_app

app = typer.Typer(name="cdq-python", help="CDQ Python CLI")
app.add_typer(analytics_app, name="analytics")


def cli():
    """Main CLI entry point."""
    app()


if __name__ == "__main__":
    cli()
