INSERT INTO recipe (
    recipe_id, name, instructions, prep_time_minutes, servings, source, is_favorite
) VALUES
    (1, 'Black Bean Tacos', 'Sauté chopped onions with black beans. Spoon into warm tortillas.', 15, 4, 'Sample recipe', 1),
    (2, 'Tomato and Black Bean Soup', 'Sauté the onion. Add tomatoes, beans, and water. Simmer until hot.', 15, 4, 'Sample recipe', 0),
    (3, 'Tomato Rice Bowl', 'Cook the rice. Serve topped with chopped tomato and warmed beans.', 10, 2, 'Sample recipe', 0);

INSERT INTO ingredient (ingredient_id, name) VALUES
    (1, 'Onion'),
    (2, 'Black beans'),
    (3, 'Tortilla'),
    (4, 'Tomato'),
    (5, 'Rice');

INSERT INTO recipe_ingredient (recipe_id, ingredient_id, quantity, unit) VALUES
    (1, 1, 2, 'each'), (1, 2, 400, 'g'), (1, 3, 8, 'each'),
    (2, 1, 1, 'each'), (2, 2, 250, 'g'), (2, 4, 4, 'each'),
    (3, 2, 200, 'g'), (3, 4, 1, 'each'), (3, 5, 150, 'g');

INSERT INTO pantry_inventory (ingredient_id, quantity_on_hand) VALUES
    (1, 1), (2, 1), (5, 1);

INSERT INTO meal_plan (recipe_id, planned_date, meal_type, servings) VALUES
    (1, '2026-11-24', 'Dinner', 4),
    (2, '2026-11-26', 'Dinner', 4);
