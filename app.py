import os
import secrets
import sqlite3
from pathlib import Path

import click
from flask import Flask, current_app, g, render_template, request, session


def get_db():
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def close_db(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def upgrade_database(db):
    recipe_columns = {column["name"] for column in db.execute("PRAGMA table_info(recipe)")}
    ingredient_columns = {column["name"] for column in db.execute("PRAGMA table_info(ingredient)")}
    has_checkoffs = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shopping_checked'"
    ).fetchone()
    if not recipe_columns or (has_checkoffs and "category" in recipe_columns
                              and "standard_unit" not in ingredient_columns):
        return

    with db:
        db.execute("BEGIN IMMEDIATE")
        recipe_columns = {column["name"] for column in db.execute("PRAGMA table_info(recipe)")}
        if "category" not in recipe_columns:
            db.execute(
                """ALTER TABLE recipe ADD COLUMN category TEXT
                   CHECK (category IN ('Poultry', 'Beef', 'Seafood', 'Pork', 'Premium', 'Breakfast'))"""
            )
        ingredient_columns = {column["name"] for column in db.execute("PRAGMA table_info(ingredient)")}
        if "standard_unit" in ingredient_columns:
            db.execute("ALTER TABLE recipe_ingredient ADD COLUMN unit TEXT COLLATE NOCASE CHECK (length(trim(unit)) > 0)")
            db.execute(
                """UPDATE recipe_ingredient SET unit = (
                       SELECT standard_unit FROM ingredient
                       WHERE ingredient.ingredient_id = recipe_ingredient.ingredient_id
                   )"""
            )
            db.execute("ALTER TABLE ingredient DROP COLUMN standard_unit")
            db.execute(
                """CREATE TABLE shopping_override (
                       week_start TEXT NOT NULL,
                       ingredient_id INTEGER NOT NULL REFERENCES ingredient (ingredient_id) ON DELETE CASCADE,
                       PRIMARY KEY (week_start, ingredient_id)
                   )"""
            )

        db.execute(
            """CREATE TABLE IF NOT EXISTS shopping_checked (
                   week_start TEXT NOT NULL,
                   ingredient_id INTEGER NOT NULL REFERENCES ingredient (ingredient_id) ON DELETE CASCADE,
                   PRIMARY KEY (week_start, ingredient_id)
               )"""
        )


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=Path(app.instance_path) / "meal_planner.sqlite",
        SECRET_KEY=os.environ.get("MEAL_PLANNER_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config is not None:
        app.config.update(test_config)
    app.teardown_appcontext(close_db)

    if Path(app.config["DATABASE"]).is_file():
        with app.app_context():
            upgrade_database(get_db())

    @app.template_global()
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    @app.before_request
    def check_csrf():
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return
        expected = session.get("csrf_token")
        submitted = request.form.getlist("csrf_token")
        if (not expected or len(submitted) != 1 or not submitted[0].isascii()
                or not secrets.compare_digest(expected, submitted[0])):
            return render_template("csrf_error.html"), 400

    @app.cli.command("init-db")
    @click.option("--seed", is_flag=True, help="Load sample data into a new database.")
    def init_db(seed):
        """Create a new database without overwriting existing data."""
        database = Path(app.config["DATABASE"])
        database.parent.mkdir(parents=True, exist_ok=True)
        try:
            database.touch(exist_ok=False)
        except FileExistsError as error:
            raise click.ClickException(f"Database already exists at {database}") from error

        try:
            with app.open_resource("schema.sql", mode="r") as schema_file:
                sql = schema_file.read()
            if seed:
                with app.open_resource("seed.sql", mode="r") as seed_file:
                    sql += "\n" + seed_file.read()
            get_db().executescript("BEGIN;\n" + sql + "\nCOMMIT;")
        except Exception:
            close_db(None)
            database.unlink()
            raise
        click.echo(f"Initialized {database}")

    from draft import drafts
    from planning import planning
    from recipes import register_recipe_routes

    register_recipe_routes(app, get_db)
    app.register_blueprint(planning)
    app.register_blueprint(drafts)

    return app
