import math
import os
import sqlite3
from datetime import date, timedelta

from flask import Blueprint, abort, redirect, render_template, request, url_for

from app import get_db

planning = Blueprint("planning", __name__)
WEEK = timedelta(days=7)
DAY = timedelta(days=1)
MEAL_TYPES = ("Breakfast", "Lunch", "Dinner", "Snack")


def parse_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use a date in YYYY-MM-DD format.")
    return parsed


def week_start(day):
    return day - timedelta(days=day.weekday())


@planning.get("/pantry")
def pantry():
    return pantry_page()


def pantry_page(error=None, ingredient_id=None, submitted=None):
    ingredients = get_db().execute(
        """SELECT i.ingredient_id, i.name, i.standard_unit,
                  COALESCE(p.quantity_on_hand, 0) AS quantity
           FROM ingredient i LEFT JOIN pantry_inventory p USING (ingredient_id)
           ORDER BY i.name COLLATE NOCASE"""
    ).fetchall()
    return render_template("pantry.html", ingredients=ingredients, error=error,
                           ingredient_id=ingredient_id, submitted=submitted), 400 if error else 200


@planning.post("/pantry/<int:ingredient_id>")
def update_pantry(ingredient_id):
    db = get_db()
    if db.execute("SELECT 1 FROM ingredient WHERE ingredient_id = ?", (ingredient_id,)).fetchone() is None:
        abort(404)
    submitted = request.form.get("quantity", "")
    try:
        quantity = float(submitted)
    except ValueError:
        quantity = -1
    if not math.isfinite(quantity) or quantity < 0:
        return pantry_page("Enter a finite quantity of zero or more.", ingredient_id, submitted)
    with db:
        db.execute(
            """INSERT INTO pantry_inventory (ingredient_id, quantity_on_hand) VALUES (?, ?)
               ON CONFLICT (ingredient_id) DO UPDATE SET quantity_on_hand = excluded.quantity_on_hand""",
            (ingredient_id, quantity),
        )
    return redirect(url_for(".pantry"), code=303)


def selected_week():
    selected = request.args.get("week")
    try:
        start = week_start(parse_date(selected) if selected is not None else date.today())
    except ValueError:
        abort(400, description="Choose a date in YYYY-MM-DD format.")

    end = start + timedelta(days=min(6, (date.max - start).days))
    return {
        "start": start,
        "end": end,
        "previous": start - WEEK if start - date.min >= WEEK else None,
        "following": start + WEEK if date.max - start >= WEEK else None,
    }


@planning.get("/planner")
def planner():
    week = selected_week()
    start, end = week["start"], week["end"]
    days = {start + i * DAY: [] for i in range((end - start).days + 1)}
    meals = get_db().execute(
        """SELECT m.*, r.name, r.category FROM meal_plan m JOIN recipe r USING (recipe_id)
           WHERE m.planned_date BETWEEN ? AND ?
           ORDER BY m.planned_date,
               CASE m.meal_type WHEN 'Breakfast' THEN 1 WHEN 'Lunch' THEN 2
                                WHEN 'Dinner' THEN 3 ELSE 4 END,
               m.meal_plan_id""",
        (start.isoformat(), end.isoformat()),
    )
    for meal in meals:
        days[date.fromisoformat(meal["planned_date"])].append(meal)

    return render_template("planner.html", days=days, week_page=".planner",
                           ai_enabled=bool(os.environ.get("OPENAI_API_KEY")), **week)


@planning.get("/shopping-list")
def shopping_list():
    week = selected_week()
    items = get_db().execute(
        """WITH weekly_needs AS (
               SELECT ri.ingredient_id,
                      SUM(ri.quantity * (CAST(m.servings AS REAL) / r.servings)) AS needed
               FROM meal_plan m
               JOIN recipe r USING (recipe_id)
               JOIN recipe_ingredient ri USING (recipe_id)
               WHERE m.planned_date BETWEEN ? AND ?
               GROUP BY ri.ingredient_id
           ), shortages AS (
               SELECT i.name, i.standard_unit, w.needed,
                      COALESCE(p.quantity_on_hand, 0) AS on_hand,
                      w.needed - COALESCE(p.quantity_on_hand, 0) AS to_buy
               FROM weekly_needs w
               JOIN ingredient i USING (ingredient_id)
               LEFT JOIN pantry_inventory p USING (ingredient_id)
           )
           SELECT name, standard_unit, to_buy
           FROM shortages
           -- Ignore floating-point residue when stock and need are effectively equal.
           WHERE to_buy > 0 AND (on_hand = 0 OR to_buy > needed * 1e-15)
           ORDER BY name COLLATE NOCASE""",
        (week["start"].isoformat(), week["end"].isoformat()),
    ).fetchall()
    return render_template("shopping_list.html", items=items, week_page=".shopping_list", **week)


def get_meal(meal_id):
    meal = get_db().execute("SELECT * FROM meal_plan WHERE meal_plan_id = ?", (meal_id,)).fetchone()
    if meal is None:
        abort(404)
    return meal


@planning.route("/planner/new", methods=["GET", "POST"])
@planning.route("/planner/<int:meal_id>/edit", methods=["GET", "POST"])
def meal_form(meal_id=None):
    existing = get_meal(meal_id) if meal_id is not None else None
    try:
        original_day = parse_date(existing["planned_date"] if existing is not None
                                  else request.args.get("day", date.today().isoformat()))
    except ValueError:
        abort(400, description="Choose a date in YYYY-MM-DD format.")

    db = get_db()
    recipes = db.execute("SELECT recipe_id, name, category FROM recipe ORDER BY name COLLATE NOCASE").fetchall()
    meal = dict(existing) if existing is not None else {
        "planned_date": original_day.isoformat(), "meal_type": "Dinner", "servings": 1,
    }
    error = None
    if request.method == "POST":
        meal = request.form.to_dict()
        try:
            planned_day = parse_date(meal.get("planned_date", ""))
        except ValueError:
            error = "Choose a valid meal date."
        try:
            recipe_id = int(meal.get("recipe_id", ""))
            servings = int(meal.get("servings", ""))
        except ValueError:
            recipe_id = servings = 0
        meal_type = meal.get("meal_type", "")
        if not any(recipe["recipe_id"] == recipe_id for recipe in recipes):
            error = error or "Choose a saved recipe."
        if not 0 < servings < 2**63:
            error = error or "Enter a positive whole number of servings within range."
        if meal_type not in MEAL_TYPES and (existing is None or meal_type != existing["meal_type"]):
            error = error or "Choose a meal type."
        if error is None:
            fields = (recipe_id, planned_day.isoformat(), meal_type, servings)
            try:
                with db:
                    if meal_id is None:
                        db.execute(
                            """INSERT INTO meal_plan (recipe_id, planned_date, meal_type, servings)
                               VALUES (?, ?, ?, ?)""", fields,
                        )
                    else:
                        changed = db.execute(
                            """UPDATE meal_plan SET recipe_id = ?, planned_date = ?, meal_type = ?, servings = ?
                               WHERE meal_plan_id = ?""", (*fields, meal_id),
                        )
                        if not changed.rowcount:
                            abort(404)
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    raise
                error = "That recipe is no longer available. Choose a saved recipe."
            else:
                return redirect(url_for(".planner", week=week_start(planned_day).isoformat()), code=303)

    meal_types = MEAL_TYPES
    if existing is not None and existing["meal_type"] not in meal_types:
        meal_types += (existing["meal_type"],)
    return render_template("meal_form.html", meal=meal, recipes=recipes, meal_types=meal_types,
                           editing=existing is not None, error=error,
                           original_week=week_start(original_day)), 400 if error else 200


@planning.post("/planner/<int:meal_id>/delete")
def delete_meal(meal_id):
    db = get_db()
    with db:
        meal = db.execute(
            "DELETE FROM meal_plan WHERE meal_plan_id = ? RETURNING planned_date", (meal_id,),
        ).fetchone()
        if meal is None:
            abort(404)
    return redirect(url_for(".planner", week=week_start(date.fromisoformat(meal["planned_date"])).isoformat()),
                    code=303)
