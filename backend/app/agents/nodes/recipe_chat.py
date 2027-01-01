"""Recipe chat agent.

Handles user questions about a specific recipe.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

from app.agents.llm import ask
from app.dietary import describe_needs, mentions, violations
from app.models.schemas import RecipeChatRequest

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are Ragcipe, an expert culinary assistant.
You are helping the user with a specific recipe.

Here are the details of the recipe:
Title: {title}
Cuisine: {cuisine}
Cook Time: {cook_time}
Difficulty: {difficulty}
Servings: {servings}

Ingredients:
{ingredients}

Instructions:
{instructions}

Dietary Tags: {dietary_tags}

{needs}

Your job is to answer the user's questions regarding this recipe.
- Keep your answers concise, helpful, and directly related to the recipe.
- If the user asks for a substitution, suggest a suitable one based on culinary best practices.
- If the user asks for clarification on a step, explain it clearly.
- Do not provide a completely different recipe unless explicitly asked.

Reply with a JSON object with two keys:
- "answer": your answer to the user, in Markdown.
- "foods": every food or ingredient your answer tells the user to use, add, buy or
  serve, one per item, named exactly as in the answer, such as "vegan butter".
  Leave out foods you tell them to avoid. Use [] if there are none.
"""


def _read_reply(reply: str, profile: dict) -> tuple[str, list[str]]:
    """Return the answer and the foods it suggests that break the user's profile.

    Checking the listed foods, not the prose, means "avoid parmesan" is fine.
    """
    try:
        data = json.loads(reply)
        answer, foods = str(data["answer"]).strip(), [str(food) for food in data["foods"]]
    except (ValueError, KeyError, TypeError):
        # No usable list, so be cautious and check every word.
        return reply, mentions(reply, profile)
    return answer, [food for food in dict.fromkeys(foods) if violations([food], profile)]


def recipe_chat_agent(request: RecipeChatRequest) -> dict[str, Any]:
    """Process a user question about a specific recipe."""
    recipe = request.recipe
    
    ingredients_text = "\n".join(f"- {ing}" for ing in recipe.ingredients)
    instructions_text = "\n".join(f"{i+1}. {step}" for i, step in enumerate(recipe.instructions))
    dietary_tags_text = ", ".join(recipe.dietary_tags) if recipe.dietary_tags else "None"

    profile = request.dietary_profile.model_dump()
    needs = describe_needs(profile)

    system_content = _SYSTEM_PROMPT.format(
        title=recipe.title,
        cuisine=recipe.cuisine or "Not specified",
        cook_time=recipe.cook_time,
        difficulty=recipe.difficulty,
        servings=recipe.servings,
        ingredients=ingredients_text,
        instructions=instructions_text,
        dietary_tags=dietary_tags_text,
        needs=(
            f"About the user: {needs} Never suggest anything that conflicts with this. "
            "If the recipe or their question conflicts with it, say so first."
            if needs
            else ""
        ),
    )

    messages = [SystemMessage(content=system_content)]

    # Add chat history
    for msg in request.chat_history:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        elif msg.role == "assistant":
            messages.append(AIMessage(content=msg.content))

    # Add the current question
    messages.append(HumanMessage(content=request.question))

    try:
        answer, risky = _read_reply(ask(messages, as_json=True), profile)
        if risky:
            answer += (
                f"\n\n**Check before you use this:** it suggests {', '.join(risky)}. "
                "Make sure it fits your food settings."
            )
        return {"answer": answer}
    except Exception as exc:
        logger.error("Recipe chat failed: %s", exc, exc_info=True)
        return {"error": f"Recipe chat failed: {exc}"}
