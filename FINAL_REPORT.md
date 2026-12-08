# Recipe & Meal Planner

## Project summary

Recipe & Meal Planner is a local Flask app for saving recipes, planning a week of meals, and turning those meals into a shopping list. It uses SQLite to track recipes, servings, pantry status, and shopping progress. The optional AI planner drafts dinners that share ingredients and tries to avoid repeating meals from the previous week.

## Database design

```mermaid
erDiagram
    RECIPE ||--o{ RECIPE_INGREDIENT : contains
    INGREDIENT ||--o{ RECIPE_INGREDIENT : appears_in
    RECIPE ||--o{ MEAL_PLAN : scheduled_in
    INGREDIENT ||--o| PANTRY_INVENTORY : tracked_in
    INGREDIENT ||--o{ SHOPPING_OVERRIDE : added_for_week
    INGREDIENT ||--o{ SHOPPING_CHECKED : bought_for_week

    RECIPE {
        int recipe_id PK
        text name
        text instructions
        int prep_time_minutes
        int servings
        text source
        int is_favorite
        text category
    }

    INGREDIENT {
        int ingredient_id PK
        text name UK
    }

    RECIPE_INGREDIENT {
        int recipe_id PK, FK
        int ingredient_id PK, FK
        real quantity
        text unit
    }

    MEAL_PLAN {
        int meal_plan_id PK
        int recipe_id FK
        text planned_date
        text meal_type
        int servings
    }

    PANTRY_INVENTORY {
        int ingredient_id PK, FK
        real quantity_on_hand
    }

    SHOPPING_OVERRIDE {
        text week_start PK
        int ingredient_id PK, FK
    }

    SHOPPING_CHECKED {
        text week_start PK
        int ingredient_id PK, FK
    }
```

The recipe–ingredient table stores the amount and optional unit for each recipe. The pantry screen treats a positive value in the existing `quantity_on_hand` column as **On hand**. The shopping list is calculated from the selected week's meals, with ingredient amounts scaled by planned servings divided by recipe servings. It shows amounts by recipe so measurements in different units remain clear.

## Demo video

[Watch the recorded project demo (may need to download file)](demo.mp4).

## What I learned

1. **Many-to-many relationships make shared ingredients practical.** Both the burrito bowl and Cobb salad reference the same garlic powder record, while each recipe stores its own amount and unit.
2. **A schema change affects data already in use.** When I moved units from the ingredient table to the recipe–ingredient table, the migration had to copy existing units into the new column. I learned to test changes with a fresh database and a copy of an existing one.
3. **Transactions keep related changes consistent.** Saving a recipe and its ingredients together prevents a bad ingredient entry from leaving a partial recipe. The same idea applies when marking an item bought updates both the shopping list and the pantry.
4. **Using the app revealed where my first design asked for too much work.** Exact pantry quantities sounded useful, but a simple **On hand** checkbox was easier to maintain. An option to add an on-hand ingredient to the shopping list still lets me buy more when I’m running low.

## AI integration

The optional draft planner ranks combinations of saved recipes by ingredient overlap and favors recipes that did not appear in the previous week. It sends shortlisted combinations and recipe details to OpenAI for a selection. I can expand each proposed meal to see its ingredients, preview what I would need to buy, swap dinner dates, or regenerate the draft. Meals enter the plan only after I approve the preview.

## How I used AI to build the project

I used Codex to turn the initial ERD from a terminal running program into a Flask app, work through features in small steps, and revise the app based on what I noticed while using it. It helped generate UI designs, test serving calculations and pantry updates, and diagnose problems such as Flask’s local port conflict and Python’s missing HTTPS certificate bundle. My feedback during testing drove changes such as per-recipe shopping quantities, the pantry search and bulk save, and swappable AI draft dates.

## Why this project interests me

I wanted to make something I would actually use. Deciding what to cook and turning several recipes into one grocery trip took enough effort that I often defaulted to air fryer chicken nuggets. I like that this project turns a database concept into a practical result. The same ingredient record can save me time while planning, shopping, and checking what I already have.

## Operational considerations

| Topic | Current approach |
| --- | --- |
| **Failover** | The manual workflow runs locally. If OpenAI returns a rate or quota limit, the draft planner uses its local recipe ranking and identifies that choice in the preview. There is no replica or automatic recovery for the SQLite file. |
| **Scaling** | The app is designed for one person on one computer. A shared deployment would need user accounts, data separated by user, and a database strategy that supports more concurrent writes. |
| **Performance** | SQLite indexes support date-range lookups, recipe references, and ingredient joins. The shopping list computes amounts in SQL, and AI draft generation shortlists up to 20 recipes before ranking combinations. |
| **Authentication** | The local app has no user login. Flask uses a signed session and checks CSRF tokens on forms that change data. The optional OpenAI credential comes from the server environment. |
| **Concurrency** | SQLite transactions group related writes, and SQLite serializes writers. Draft approval takes a write transaction and checks that the selected dinner dates are still free before inserting meals. |
