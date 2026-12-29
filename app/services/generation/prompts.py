"""Deterministic text prompts from curated food facts."""

from app.database.models import Food


BASE_NEGATIVE = (
    "text, watermark, logo, branding, people, hands, cutlery blocking food, "
    "unrelated dishes, excessive garnish, illustration, CGI, artificial texture, "
    "blurry, deformed food, burnt food, oversaturated, extreme shadows"
)


def food_prompts(food: Food) -> tuple[str, str]:
    if food.needs_review or food.dietary_type == "Unknown":
        raise ValueError(f"Review the food identity and dietary type for {food.canonical_name}")
    ingredients = ", ".join(item.strip() for item in food.primary_ingredients.split(";") if item.strip())
    parts = [
        f"Professional photorealistic commercial food photography of authentic {food.cuisine} {food.canonical_name}",
        food.serving_description,
        f"made with {ingredients}" if ingredients else "",
        food.preparation_style,
        "natural portion, simple serving ware, centered square composition",
        "soft studio lighting, warm neutral beige background, realistic appetizing texture",
        "no branding, no text",
    ]
    positive = ", ".join(part for part in parts if part)
    negative = BASE_NEGATIVE
    if food.dietary_type in {"Vegetarian", "Vegan"}:
        negative += ", meat, chicken, fish, seafood, egg"
    if food.dietary_type == "Vegan":
        negative += ", dairy, cheese, cream, butter"
    return positive, negative
