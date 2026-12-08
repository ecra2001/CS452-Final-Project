import json
import os
import sqlite3
from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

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


def pantry_ingredients(db):
    return db.execute(
        """SELECT i.ingredient_id, i.name, COALESCE(p.quantity_on_hand > 0, 0) AS on_hand
           FROM ingredient i LEFT JOIN pantry_inventory p USING (ingredient_id)
           WHERE EXISTS (
               SELECT 1 FROM recipe_ingredient ri WHERE ri.ingredient_id = i.ingredient_id
           )
           ORDER BY i.name COLLATE NOCASE"""
    ).fetchall()


@planning.route("/pantry", methods=["GET", "POST"])
def pantry():
    db = get_db()
    if request.method == "GET":
        return render_template("pantry.html", ingredients=pantry_ingredients(db))

    original = set(request.form.getlist("original_on_hand"))
    selected = set(request.form.getlist("on_hand"))
    changed = original ^ selected
    if changed:
        with db:
            db.execute("BEGIN IMMEDIATE")
            for ingredient in pantry_ingredients(db):
                ingredient_id = ingredient["ingredient_id"]
                key = str(ingredient_id)
                if key in changed:
                    save_pantry_status(db, ingredient_id, key in selected)
                    if key not in selected:
                        db.execute("DELETE FROM shopping_checked WHERE ingredient_id = ?", (ingredient_id,))
    flash("Pantry saved.", "pantry")
    return redirect(url_for(".pantry"), code=303)


def save_pantry_status(db, ingredient_id, on_hand):
    db.execute(
        """INSERT INTO pantry_inventory (ingredient_id, quantity_on_hand) VALUES (?, ?)
           ON CONFLICT (ingredient_id) DO UPDATE SET quantity_on_hand = excluded.quantity_on_hand""",
        (ingredient_id, int(on_hand)),
    )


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


def shopping_items(db, week, draft_entries=()):
    rows = db.execute(
        """WITH planned_meals AS (
               SELECT recipe_id, planned_date, servings
               FROM meal_plan
               WHERE planned_date BETWEEN :start AND :end
               UNION ALL
               SELECT json_extract(value, '$[0]'), json_extract(value, '$[1]'),
                      json_extract(value, '$[2]')
               FROM json_each(:draft_entries)
           ), weekly_needs AS (
               SELECT ri.ingredient_id, ri.unit, r.recipe_id, r.name AS recipe_name,
                      MIN(m.planned_date) AS first_date,
                      SUM(ri.quantity * (CAST(m.servings AS REAL) / r.servings)) AS needed
               FROM planned_meals m
               JOIN recipe r USING (recipe_id)
               JOIN recipe_ingredient ri USING (recipe_id)
               GROUP BY ri.ingredient_id, r.recipe_id
           )
           SELECT i.ingredient_id, i.name, w.unit, w.needed, w.recipe_name,
                  COALESCE(p.quantity_on_hand > 0, 0) AS on_hand,
                  o.ingredient_id IS NOT NULL AS added,
                  c.ingredient_id IS NOT NULL AS checked
           FROM weekly_needs w
           JOIN ingredient i USING (ingredient_id)
           LEFT JOIN pantry_inventory p USING (ingredient_id)
           LEFT JOIN shopping_override o ON o.ingredient_id = i.ingredient_id
                                         AND o.week_start = :start
           LEFT JOIN shopping_checked c ON c.ingredient_id = i.ingredient_id
                                        AND c.week_start = :start
           ORDER BY i.name COLLATE NOCASE, w.first_date, w.recipe_name COLLATE NOCASE, w.recipe_id""",
        {
            "start": week["start"].isoformat(), "end": week["end"].isoformat(),
            "draft_entries": json.dumps(draft_entries),
        },
    )
    items = {}
    for row in rows:
        item = items.setdefault(row["ingredient_id"], {
            "ingredient_id": row["ingredient_id"], "name": row["name"],
            "on_hand": row["on_hand"], "added": row["added"],
            "checked": row["checked"], "amounts": [],
        })
        item["amounts"].append((row["recipe_name"], row["needed"], row["unit"]))
    to_buy, in_pantry = [], []
    for item in items.values():
        if item["checked"] or (item["on_hand"] and not item["added"]):
            in_pantry.append(item)
        else:
            to_buy.append(item)
    return to_buy, in_pantry


@planning.get("/shopping-list")
def shopping_list():
    week = selected_week()
    to_buy, in_pantry = shopping_items(get_db(), week)
    return render_template("shopping_list.html", to_buy=to_buy, in_pantry=in_pantry,
                           week_page=".shopping_list", **week)


@planning.post("/shopping-list/<int:ingredient_id>")
def update_shopping_list(ingredient_id):
    week = selected_week()
    start = week["start"].isoformat()
    db = get_db()
    action = request.form.get("action")
    with db:
        if action == "add":
            db.execute(
                """INSERT OR IGNORE INTO shopping_override (week_start, ingredient_id)
                   SELECT :start, ri.ingredient_id
                   FROM meal_plan m
                   JOIN recipe_ingredient ri USING (recipe_id)
                   JOIN pantry_inventory p USING (ingredient_id)
                   WHERE m.planned_date BETWEEN :start AND :end
                     AND ri.ingredient_id = :ingredient_id AND p.quantity_on_hand > 0
                   LIMIT 1""",
                {"start": start, "end": week["end"].isoformat(), "ingredient_id": ingredient_id},
            )
        elif action == "undo":
            db.execute("DELETE FROM shopping_override WHERE week_start = ? AND ingredient_id = ?",
                       (start, ingredient_id))
        elif action == "check":
            checked = db.execute(
                """INSERT OR IGNORE INTO shopping_checked (week_start, ingredient_id)
                   SELECT :start, ri.ingredient_id
                   FROM meal_plan m
                   JOIN recipe_ingredient ri USING (recipe_id)
                   WHERE m.planned_date BETWEEN :start AND :end
                     AND ri.ingredient_id = :ingredient_id
                   LIMIT 1""",
                {"start": start, "end": week["end"].isoformat(), "ingredient_id": ingredient_id},
            )
            if checked.rowcount:
                save_pantry_status(db, ingredient_id, True)
        elif action == "uncheck":
            unchecked = db.execute(
                "DELETE FROM shopping_checked WHERE week_start = ? AND ingredient_id = ?",
                (start, ingredient_id),
            )
            if unchecked.rowcount:
                db.execute(
                    """INSERT OR IGNORE INTO shopping_override (week_start, ingredient_id)
                       SELECT ?, ingredient_id FROM pantry_inventory
                       WHERE ingredient_id = ? AND quantity_on_hand > 0""",
                    (start, ingredient_id),
                )
        else:
            abort(400, description="Choose a valid shopping list action.")
    return redirect(url_for(".shopping_list", week=start), code=303)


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
    recipes = db.execute("SELECT recipe_id, name, category, servings FROM recipe ORDER BY name COLLATE NOCASE").fetchall()
    meal = dict(existing) if existing is not None else {
        "planned_date": original_day.isoformat(), "meal_type": "Dinner",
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
