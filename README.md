# Recipe & Meal Planner

## Local setup

From the project directory, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app init-db --seed
python -m flask --app app run --port 5001
```

Open http://127.0.0.1:5001/ to manage recipes, pantry stock, and weekly meals. The SQLite
database is stored at `instance/meal_planner.sqlite`. Omit `--seed` to
start with an empty database. Initialization refuses to overwrite an existing file.

Recipe ingredients can include a unit or just a quantity. Mark ingredients
**On hand** in the pantry. The shopping list excludes those ingredients
by default. If you need more, use **Add to shopping list** under **On hand**
for the selected week. The list shows each recipe’s planned amount and unit separately.

See [the project overview](PROJECT_OVERVIEW.md) for the ERD and planned features.

## Form security

Forms use CSRF tokens tied to the Flask session. The server generates a
signing key at startup. Set `MEAL_PLANNER_SECRET_KEY` to a strong, private
value if sessions should survive server restarts.

## Optional AI meal draft

Set `OPENAI_API_KEY` in your shell before starting Flask to enable **Generate
AI draft** in the weekly planner. The draft uses the OpenAI Responses API.
You can set `MEAL_PLANNER_AI_MODEL` to override the default `gpt-4o-mini`.
Generating a draft sends recipe names, IDs, ingredient names, serving counts,
and whether shortlisted recipes appeared in the previous week to OpenAI.
The planner fills open dinner dates with distinct saved recipes, prioritizing
recipes absent from the previous week and considering shared ingredients.
Select **Generate another draft** for a different set when one is available.
When OpenAI returns a rate or quota limit, the planner uses its local ranking
and labels the preview accordingly. Select **Approve and add meals** to save
the preview.
