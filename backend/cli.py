import click
from flask.cli import AppGroup

from backend.app import db


admin_cli = AppGroup("admin")


@admin_cli.command("check")
def check():
    db.session.execute(db.text("SELECT 1"))
    click.echo("Database connection successful.")
