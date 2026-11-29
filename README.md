# Recipe & Meal Planner

## Local setup

From the project directory, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app init-db --seed
python -m flask --app app run
```

Open http://127.0.0.1:5000/ to manage recipes, pantry stock, and weekly meals. The SQLite
database is stored at `instance/meal_planner.sqlite`. Omit `--seed` to
start with an empty database. Initialization refuses to overwrite an existing file.

The sample plan schedules black bean tacos and tomato and black bean soup
in the week of November 23, 2026. Together they need three onions, and
the pantry has one. Open **View shopping list** from that week in the planner
to see two onions to buy. The list uses current pantry quantities.

See [the project overview](PROJECT_OVERVIEW.md) for the ERD and planned features.

## Form security

Forms use CSRF tokens tied to the Flask session. The server generates a
signing key at startup. Set `MEAL_PLANNER_SECRET_KEY` to a strong, private
value if sessions should survive server restarts.

## Optional AI meal draft

Set `OPENAI_API_KEY` in your shell before starting Flask to enable **Generate
AI draft** in the weekly planner. The draft uses the OpenAI Responses API.
You can set `MEAL_PLANNER_AI_MODEL` to override the default `gpt-4o-mini`.
Generating a draft sends up to 20 saved recipe names, IDs, ingredient names,
and serving counts to OpenAI. It suggests up to three dinners on open dates
in the selected week. Review the suggestions and select **Approve and add
meals** to save them.
