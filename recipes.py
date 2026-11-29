import math
import sqlite3

from flask import abort, redirect, render_template, request, url_for


RECIPE_CATEGORIES = ("Poultry", "Beef", "Seafood", "Pork", "Premium", "Breakfast")


def recipe_form_data(form, category_required):
    name = form.get("name", "").strip()
    instructions = form.get("instructions", "").strip()
    if not name or not instructions:
        raise ValueError("Enter a recipe name and instructions.")

    try:
        prep_time = int(form.get("prep_time_minutes", ""))
        servings = int(form.get("servings", ""))
    except ValueError:
        raise ValueError("Enter whole numbers for prep time and servings.") from None
    if not 0 <= prep_time < 2**63 or not 0 < servings < 2**63:
        raise ValueError("Enter a nonnegative prep time and a positive serving count within range.")

    category = form.get("category", "")
    if (category_required or category) and category not in RECIPE_CATEGORIES:
        raise ValueError("Choose a recipe category.")

    names = form.getlist("ingredient_name")
    units = form.getlist("ingredient_unit")
    quantities = form.getlist("ingredient_quantity")
    if not len(names) == len(units) == len(quantities):
        raise ValueError("Each ingredient row needs a name, unit, and quantity.")

    ingredients = []
    for position, (ingredient, unit, quantity) in enumerate(zip(names, units, quantities), 1):
        ingredient, unit, quantity = ingredient.strip(), unit.strip(), quantity.strip()
        if not (ingredient or unit or quantity):
            continue
        try:
            amount = float(quantity)
        except ValueError:
            amount = 0
        if not ingredient or not unit or not math.isfinite(amount) or amount <= 0:
            raise ValueError(f"Ingredient {position} needs a name, a unit, and a positive quantity.")
        ingredients.append((ingredient, unit, amount))

    fields = (name, instructions, prep_time, servings, form.get("source", "").strip() or None,
              int("is_favorite" in form), category or None)
    return fields, ingredients


def save_recipe(db, recipe_id, fields, ingredients):
    with db:
        if recipe_id is None:
            recipe_id = db.execute(
                """INSERT INTO recipe
                   (name, instructions, prep_time_minutes, servings, source, is_favorite, category)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                fields,
            ).lastrowid
        else:
            updated = db.execute(
                """UPDATE recipe
                   SET name = ?, instructions = ?, prep_time_minutes = ?, servings = ?,
                       source = ?, is_favorite = ?, category = ?
                   WHERE recipe_id = ?""",
                (*fields, recipe_id),
            )
            if not updated.rowcount:
                abort(404)
            db.execute("DELETE FROM recipe_ingredient WHERE recipe_id = ?", (recipe_id,))

        used_ingredients = set()
        for name, unit, quantity in ingredients:
            existing = db.execute(
                "SELECT ingredient_id, standard_unit FROM ingredient WHERE name = ?", (name,),
            ).fetchone()
            if existing is None:
                ingredient_id = db.execute(
                    "INSERT INTO ingredient (name, standard_unit) VALUES (?, ?)", (name, unit),
                ).lastrowid
            else:
                ingredient_id = existing["ingredient_id"]
                if unit != existing["standard_unit"]:
                    raise ValueError(f'{name} uses the standard unit "{existing["standard_unit"]}".')
            if ingredient_id in used_ingredients:
                raise ValueError(f"Combine the quantities for {name} into one row.")
            used_ingredients.add(ingredient_id)
            db.execute(
                "INSERT INTO recipe_ingredient (recipe_id, ingredient_id, quantity) VALUES (?, ?, ?)",
                (recipe_id, ingredient_id, quantity),
            )
    return recipe_id


def register_recipe_routes(app, get_db):
    def get_recipe(recipe_id):
        recipe = get_db().execute(
            "SELECT * FROM recipe WHERE recipe_id = ?", (recipe_id,),
        ).fetchone()
        if recipe is None:
            abort(404)
        return dict(recipe)

    def get_ingredients(recipe_id):
        return get_db().execute(
            """SELECT i.name, i.standard_unit AS unit, ri.quantity
               FROM recipe_ingredient ri JOIN ingredient i USING (ingredient_id)
               WHERE ri.recipe_id = ? ORDER BY ri.rowid""",
            (recipe_id,),
        ).fetchall()

    @app.get("/")
    def index():
        query = request.args.get("q", "").strip()
        favorites = request.args.get("favorites") == "1"
        recipes = get_db().execute(
            """SELECT recipe_id, name, prep_time_minutes, servings, is_favorite, category
               FROM recipe
               WHERE instr(lower(name), lower(?)) > 0 AND (? = 0 OR is_favorite = 1)
               ORDER BY name COLLATE NOCASE, recipe_id""",
            (query, favorites),
        ).fetchall()
        return render_template("recipes.html", recipes=recipes, query=query, favorites=favorites)

    @app.get("/recipes/<int:recipe_id>")
    def recipe_detail(recipe_id):
        return render_template("recipe.html", recipe=get_recipe(recipe_id),
                               ingredients=get_ingredients(recipe_id))

    @app.route("/recipes/new", methods=["GET", "POST"])
    @app.route("/recipes/<int:recipe_id>/edit", methods=["GET", "POST"])
    def recipe_form(recipe_id=None):
        recipe = get_recipe(recipe_id) if recipe_id is not None else {}
        ingredients = get_ingredients(recipe_id) if recipe_id is not None else []
        category_required = recipe_id is None or bool(recipe.get("category"))
        error = None
        if request.method == "POST":
            form = request.form
            try:
                fields, entries = recipe_form_data(form, category_required)
                saved_id = save_recipe(get_db(), recipe_id, fields, entries)
            except ValueError as exc:
                error = str(exc)
                recipe = form.to_dict()
                if recipe_id is not None:
                    recipe["recipe_id"] = recipe_id
                ingredients = [
                    dict(name=name, unit=unit, quantity=quantity)
                    for name, unit, quantity in zip(form.getlist("ingredient_name"),
                                                    form.getlist("ingredient_unit"),
                                                    form.getlist("ingredient_quantity"))
                ]
            else:
                return redirect(url_for("recipe_detail", recipe_id=saved_id), code=303)
        catalog = get_db().execute("SELECT name, standard_unit FROM ingredient ORDER BY name").fetchall()
        return render_template("recipe_form.html", recipe=recipe, ingredients=ingredients,
                               catalog=catalog, editing=recipe_id is not None, error=error,
                               categories=RECIPE_CATEGORIES, category_required=category_required), 400 if error else 200

    @app.post("/recipes/<int:recipe_id>/favorite")
    def set_favorite(recipe_id):
        db = get_db()
        with db:
            result = db.execute("UPDATE recipe SET is_favorite = ? WHERE recipe_id = ?",
                                (int(request.form.get("favorite") == "1"), recipe_id))
            if not result.rowcount:
                abort(404)
        return redirect(url_for("recipe_detail", recipe_id=recipe_id), code=303)

    @app.post("/recipes/<int:recipe_id>/delete")
    def delete_recipe(recipe_id):
        db = get_db()
        try:
            with db:
                if not db.execute("DELETE FROM recipe WHERE recipe_id = ?", (recipe_id,)).rowcount:
                    abort(404)
        except sqlite3.IntegrityError:
            return render_template(
                "recipe.html", recipe=get_recipe(recipe_id), ingredients=get_ingredients(recipe_id),
                error="This recipe is scheduled in a meal plan. Remove the planned meals before deleting it.",
            ), 409
        return redirect(url_for("index"), code=303)
