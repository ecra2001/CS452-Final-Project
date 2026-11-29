INSERT INTO recipe (
    recipe_id, name, instructions, prep_time_minutes, servings, source, is_favorite
) VALUES
    (1, 'Black Bean Tacos', 'Sauté chopped onions with black beans. Spoon into warm tortillas.', 15, 4, 'Sample recipe', 1),
    (2, 'Tomato and Black Bean Soup', 'Sauté the onion. Add tomatoes, beans, and water. Simmer until hot.', 15, 4, 'Sample recipe', 0),
    (3, 'Tomato Rice Bowl', 'Cook the rice. Serve topped with chopped tomato and warmed beans.', 10, 2, 'Sample recipe', 0);

INSERT INTO ingredient (ingredient_id, name, standard_unit) VALUES
    (1, 'Onion', 'each'),
    (2, 'Black beans', 'g'),
    (3, 'Tortilla', 'each'),
    (4, 'Tomato', 'each'),
    (5, 'Rice', 'g');

INSERT INTO recipe_ingredient (recipe_id, ingredient_id, quantity) VALUES
    (1, 1, 2), (1, 2, 400), (1, 3, 8),
    (2, 1, 1), (2, 2, 250), (2, 4, 4),
    (3, 2, 200), (3, 4, 1), (3, 5, 150);

INSERT INTO pantry_inventory (ingredient_id, quantity_on_hand) VALUES
    (1, 1), (2, 400), (5, 200);

INSERT INTO meal_plan (recipe_id, planned_date, meal_type, servings) VALUES
    (1, '2026-11-24', 'Dinner', 4),
    (2, '2026-11-26', 'Dinner', 4);
