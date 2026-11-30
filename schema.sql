CREATE TABLE recipe (
    recipe_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    instructions TEXT NOT NULL,
    prep_time_minutes INTEGER NOT NULL
        CHECK (typeof(prep_time_minutes) = 'integer' AND prep_time_minutes >= 0),
    servings INTEGER NOT NULL
        CHECK (typeof(servings) = 'integer' AND servings > 0),
    source TEXT,
    is_favorite INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
    category TEXT CHECK (category IN ('Poultry', 'Beef', 'Seafood', 'Pork', 'Premium', 'Breakfast'))
);

CREATE TABLE ingredient (
    ingredient_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK (length(trim(name)) > 0)
);

CREATE TABLE recipe_ingredient (
    recipe_id INTEGER NOT NULL REFERENCES recipe (recipe_id) ON DELETE CASCADE,
    ingredient_id INTEGER NOT NULL REFERENCES ingredient (ingredient_id),
    quantity REAL NOT NULL
        CHECK (typeof(quantity) IN ('integer', 'real') AND quantity > 0),
    unit TEXT COLLATE NOCASE CHECK (length(trim(unit)) > 0),
    PRIMARY KEY (recipe_id, ingredient_id)
);

CREATE TABLE pantry_inventory (
    ingredient_id INTEGER PRIMARY KEY REFERENCES ingredient (ingredient_id),
    quantity_on_hand REAL NOT NULL
        CHECK (typeof(quantity_on_hand) IN ('integer', 'real') AND quantity_on_hand >= 0)
);

CREATE TABLE meal_plan (
    meal_plan_id INTEGER PRIMARY KEY,
    recipe_id INTEGER NOT NULL REFERENCES recipe (recipe_id) ON DELETE RESTRICT,
    planned_date TEXT NOT NULL
        CHECK (date(planned_date, '+0 days') IS NOT NULL
               AND date(planned_date, '+0 days') = planned_date),
    meal_type TEXT NOT NULL CHECK (length(trim(meal_type)) > 0),
    servings INTEGER NOT NULL
        CHECK (typeof(servings) = 'integer' AND servings > 0)
);

CREATE INDEX meal_plan_planned_date_idx ON meal_plan (planned_date);
CREATE INDEX meal_plan_recipe_id_idx ON meal_plan (recipe_id);
CREATE INDEX recipe_ingredient_ingredient_id_idx ON recipe_ingredient (ingredient_id);

CREATE TABLE shopping_override (
    week_start TEXT NOT NULL,
    ingredient_id INTEGER NOT NULL REFERENCES ingredient (ingredient_id) ON DELETE CASCADE,
    PRIMARY KEY (week_start, ingredient_id)
);

CREATE TABLE shopping_checked (
    week_start TEXT NOT NULL,
    ingredient_id INTEGER NOT NULL REFERENCES ingredient (ingredient_id) ON DELETE CASCADE,
    PRIMARY KEY (week_start, ingredient_id)
);
