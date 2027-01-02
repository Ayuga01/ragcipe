"""
Pydantic request / response schemas for the Recipe Generator API.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.limits import MAX_PHOTO_CHARS

# Everything here ends up in a paid prompt, so sizes are limited.
Name = Annotated[str, AfterValidator(lambda text: text[:100])]
Choices = Annotated[list[Name], Field(max_length=30)]


# ---------------------------------------------------------------------------
# Dietary profile — user's food preferences & restrictions
# ---------------------------------------------------------------------------

class DietaryProfile(BaseModel):
    """Comprehensive dietary preference object sent with every recipe request."""

    diet_type: Literal[
        "vegetarian", "vegan", "eggetarian",
        "pescatarian", "non-vegetarian", "flexitarian",
    ] = "non-vegetarian"

    cuisines: Choices = Field(default_factory=lambda: ["any"])

    protein_preference: Literal[
        "high_protein", "moderate", "low_protein", "no_preference",
    ] = "no_preference"

    calorie_preference: Literal[
        "low_calorie", "moderate", "high_calorie", "no_preference",
    ] = "no_preference"

    carb_preference: Literal[
        "low_carb", "keto", "moderate", "no_preference",
    ] = "no_preference"

    spice_level: Literal[
        "no_spice", "mild", "medium", "spicy", "extra_spicy",
    ] = "medium"

    sweetness: Literal[
        "savory_only", "slightly_sweet", "moderate", "sweet", "dessert",
    ] = "moderate"

    allergies: Choices = Field(default_factory=lambda: ["none"])
    intolerances: Choices = Field(default_factory=lambda: ["none"])
    religious_restrictions: Choices = Field(default_factory=lambda: ["none"])

    cooking_time: Literal[
        "under_15_min", "under_30_min", "under_60_min", "no_limit",
    ] = "no_limit"

    skill_level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    serving_size: int = 2
    disliked_ingredients: list[Name] = Field(default_factory=list, max_length=100)
    additional_notes: str = Field(default="", max_length=500)


# ---------------------------------------------------------------------------
# Ingredient detection (image → ingredients)
# ---------------------------------------------------------------------------

class DetectIngredientsRequest(BaseModel):
    """Image for ingredient detection as base64 or a data URL."""
    image_data: str = Field(max_length=MAX_PHOTO_CHARS)


class DetectIngredientsResponse(BaseModel):
    """Detected ingredients with confidence scores."""
    ingredients: list[dict]  # [{"name": str, "confidence": float}, ...]
    raw_description: str


# ---------------------------------------------------------------------------
# Recipe generation
# ---------------------------------------------------------------------------

class GenerateRecipesRequest(BaseModel):
    """Input for the full recipe generation pipeline."""
    ingredients: list[Name] = Field(default_factory=list, max_length=40)
    dietary_profile: DietaryProfile = Field(default_factory=DietaryProfile)
    image_data: str | None = Field(default=None, max_length=MAX_PHOTO_CHARS)


class Recipe(BaseModel):
    """A single recipe returned by the system."""
    title: str
    ingredients: list[str]
    instructions: list[str]
    cook_time: str
    difficulty: str
    servings: int
    note: str = ""  # why the servings differ from what was asked
    source: Literal["recipe book", "web"]
    source_url: str = ""
    cuisine: str = ""
    dietary_tags: list[str] = Field(default_factory=list)
    missing_ingredients: list[str] = Field(default_factory=list)
    substitutions: list[dict] = Field(default_factory=list)


class GenerateRecipesResponse(BaseModel):
    """Full response containing generated recipes and detected ingredients."""
    recipes: list[Recipe]
    detected_ingredients: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Recipe Chat
# ---------------------------------------------------------------------------

class RecipeChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, AfterValidator(lambda text: text[:4000])]


def _short_enough(recipe: Recipe) -> Recipe:
    # Swaps and links are not part of the prompt.
    if len(recipe.model_dump_json(exclude={"substitutions", "source_url"})) > 20_000:
        raise ValueError("The recipe is too long to ask about.")
    return recipe


class RecipeChatRequest(BaseModel):
    recipe: Annotated[Recipe, AfterValidator(_short_enough)]
    question: str = Field(max_length=500)
    # Older messages are left out, as the whole chat is paid for on every question.
    chat_history: Annotated[
        list[RecipeChatMessage], AfterValidator(lambda messages: messages[-10:])
    ] = Field(default_factory=list)
    dietary_profile: DietaryProfile = Field(default_factory=DietaryProfile)


class RecipeChatResponse(BaseModel):
    answer: str


# ---------------------------------------------------------------------------
# Swaps for missing ingredients
# ---------------------------------------------------------------------------

class FindSwapsRequest(BaseModel):
    recipe: Annotated[Recipe, AfterValidator(_short_enough)]
    ingredients: list[Name] = Field(default_factory=list, max_length=40)  # what the cook has
    dietary_profile: DietaryProfile = Field(default_factory=DietaryProfile)


class FindSwapsResponse(BaseModel):
    substitutions: list[dict]


# ---------------------------------------------------------------------------
# Method for swapped ingredients
# ---------------------------------------------------------------------------

class UsedSwap(BaseModel):
    ingredient: str = Field(max_length=500)  # the recipe's ingredient line
    substitute: str = Field(min_length=1, max_length=200)


class AdaptMethodRequest(BaseModel):
    recipe: Annotated[Recipe, AfterValidator(_short_enough)]
    swaps: list[UsedSwap] = Field(min_length=1, max_length=40)
    dietary_profile: DietaryProfile = Field(default_factory=DietaryProfile)


class AdaptMethodResponse(BaseModel):
    amounts: list[str]  # one for each swap, in the same order
    instructions: list[str]


# ---------------------------------------------------------------------------
# Saved Recipes
# ---------------------------------------------------------------------------

# Names the browser when the visitor isn't signed in.
SessionId = Annotated[str, Field(max_length=100)]


class SaveRecipeRequest(BaseModel):
    session_id: SessionId = ""
    recipe: Recipe


class SavedRecipeResponse(BaseModel):
    id: str | int
    title: str
    recipe_data: dict
    created_at: str


class DeleteRecipeRequest(BaseModel):
    session_id: SessionId = ""
    recipe_id: str | int


# ---------------------------------------------------------------------------
# Accounts and shopping list
# ---------------------------------------------------------------------------

ItemId = Annotated[str, Field(min_length=1, max_length=2000)]


class ShoppingItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: ItemId
    text: str = Field(min_length=1, max_length=500)
    recipe: str = Field(default="", max_length=300, alias="from")
    done: bool = False


class ShoppingList(BaseModel):
    items: list[ShoppingItem]


class ShoppingChanges(BaseModel):
    items: list[ShoppingItem] = Field(default_factory=list, max_length=100)
    removed: list[ItemId] = Field(default_factory=list, max_length=100)


class ClaimRequest(BaseModel):
    """What a browser kept before its visitor signed in."""
    session_id: str = Field(min_length=1, max_length=100)
    items: list[ShoppingItem] = Field(default_factory=list, max_length=500)
