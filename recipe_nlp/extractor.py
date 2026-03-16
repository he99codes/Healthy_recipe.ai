"""
recipe_nlp/extractor.py
────────────────────────────────────────────────────────────────
Stage 2b: Structured Ingredient Extraction
Takes raw ingredient mentions from the parser and produces a clean,
normalized JSON structure:

{
  "ingredients": [
    {"name": "butter", "quantity": "2 cups", "method": ""},
    {"name": "chicken", "quantity": "200g",  "method": "fried"},
    {"name": "cheese",  "quantity": "",       "method": ""}
  ],
  "cooking_methods": ["fried", "baked"],
  "servings_hint": 4,
  "raw_text": "..."
}
"""

from __future__ import annotations

import re
import json
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any

from recipe_nlp.parser import RecipeParser, RawIngredientMention
from utils.config import config, NLPConfig
from utils.logger import logger


# ── Output Schema ─────────────────────────────────────────────

@dataclass
class Ingredient:
    name: str
    quantity: str = ""
    unit: str = ""
    method: str = ""
    is_high_risk: bool = False
    is_healthy: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "unit": self.unit,
            "method": self.method,
        }


@dataclass
class RecipeStructure:
    ingredients: List[Ingredient] = field(default_factory=list)
    cooking_methods: List[str] = field(default_factory=list)
    servings_hint: int = 4
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ingredients": [i.to_dict() for i in self.ingredients],
            "cooking_methods": self.cooking_methods,
            "servings_hint": self.servings_hint,
            "raw_text": self.raw_text,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


# ── Normalization Helpers ─────────────────────────────────────

FRACTION_MAP = {
    "½": 0.5, "⅓": 0.333, "⅔": 0.667, "¼": 0.25,
    "¾": 0.75, "⅛": 0.125, "⅜": 0.375,
}

# Common ingredient name aliases → canonical form
INGREDIENT_ALIASES = {
    "cloves": "garlic",         # "2 cloves" often means garlic
    "tbsp": "",                 # skip unit-only tokens
    "tsp": "",
    "oz": "",
    "lb": "",
    "lbs": "",
}

# Ingredient blacklist (non-food tokens that sneak through)
INGREDIENT_BLACKLIST = {
    "recipe", "dish", "meal", "food", "step", "minute", "minutes",
    "hour", "hours", "degree", "degrees", "temperature", "heat",
    "pan", "pot", "oven", "skillet", "bowl", "plate", "cup",
    "spoon", "knife", "board", "cutting",
}

HIGH_RISK = {
    "butter", "lard", "shortening", "margarine", "cream cheese",
    "heavy cream", "double cream", "bacon", "sausage",
    "white sugar", "corn syrup", "mayonnaise",
}

HEALTHY_MARKERS = {
    "spinach", "kale", "broccoli", "cauliflower", "carrot", "celery",
    "apple", "banana", "berry", "blueberry", "strawberry", "salmon",
    "tuna", "quinoa", "oat", "lentil", "chickpea", "bean", "almond",
    "walnut", "avocado", "olive oil",
}


class RecipeExtractor:
    """
    High-level recipe extractor.

    Orchestrates the parser and applies normalization, deduplication,
    and structured output generation.

    Usage:
        extractor = RecipeExtractor()
        structure = extractor.extract("Take 2 cups of butter and fry the chicken...")
        print(structure.to_json())
    """

    def __init__(self, cfg: NLPConfig = None):
        self.cfg = cfg or config.nlp
        self.parser = RecipeParser(cfg)

    def extract(self, recipe_text: str) -> RecipeStructure:
        """
        Extract structured recipe data from raw text.

        Args:
            recipe_text: Raw recipe text (transcribed or typed).

        Returns:
            RecipeStructure with ingredients, methods, servings hint.
        """
        logger.info("Extracting structured recipe data from text...")
        recipe_text = self._preprocess(recipe_text)

        raw_mentions = self.parser.extract_raw_mentions(recipe_text)
        ingredients = self._normalize_mentions(raw_mentions)
        ingredients = self._deduplicate(ingredients)
        ingredients = self._annotate_health_flags(ingredients)

        cooking_methods = self._extract_all_methods(recipe_text)
        servings = self._extract_servings(recipe_text)

        structure = RecipeStructure(
            ingredients=ingredients,
            cooking_methods=cooking_methods,
            servings_hint=servings,
            raw_text=recipe_text,
        )

        logger.info(
            f"Extracted {len(ingredients)} ingredients, "
            f"{len(cooking_methods)} methods, "
            f"{servings} servings."
        )
        return structure

    def _preprocess(self, text: str) -> str:
        """Clean and normalize input text."""
        # Replace unicode fractions
        for char, val in FRACTION_MAP.items():
            text = text.replace(char, str(val))

        # Normalize whitespace
        text = re.sub(r"\s+", " ", text).strip()

        # Fix common abbreviations
        text = re.sub(r"\btbsp\b", "tablespoon", text, flags=re.IGNORECASE)
        text = re.sub(r"\btbs\b",  "tablespoon", text, flags=re.IGNORECASE)
        text = re.sub(r"\btsp\b",  "teaspoon",   text, flags=re.IGNORECASE)
        text = re.sub(r"\boz\b",   "ounce",      text, flags=re.IGNORECASE)
        text = re.sub(r"\blbs?\b", "pound",      text, flags=re.IGNORECASE)

        return text

    def _normalize_mentions(
        self, mentions: List[RawIngredientMention]
    ) -> List[Ingredient]:
        """Convert raw mentions to normalized Ingredient objects."""
        ingredients = []

        for m in mentions:
            name = self._normalize_name(m.food_token)
            if not name:
                continue

            qty_str = self._normalize_quantity(m.quantity_str, m.unit_str)

            ing = Ingredient(
                name=name,
                quantity=qty_str,
                unit=m.unit_str,
                method=m.method_str,
            )
            ingredients.append(ing)

        return ingredients

    def _normalize_name(self, raw: str) -> str:
        """Normalize an ingredient name token."""
        name = raw.lower().strip()

        # Skip blacklisted tokens
        if name in INGREDIENT_BLACKLIST:
            return ""

        # Skip very short tokens
        if len(name) <= 2:
            return ""

        # Apply aliases
        if name in INGREDIENT_ALIASES:
            alias = INGREDIENT_ALIASES[name]
            return alias  # empty string → skip

        return name

    def _normalize_quantity(self, qty: str, unit: str) -> str:
        """Build a human-readable quantity+unit string."""
        parts = []
        if qty:
            parts.append(qty)
        if unit:
            parts.append(unit)
        return " ".join(parts)

    def _deduplicate(self, ingredients: List[Ingredient]) -> List[Ingredient]:
        """Remove duplicate ingredient entries, keeping the richer one."""
        seen: Dict[str, Ingredient] = {}

        for ing in ingredients:
            if ing.name in seen:
                existing = seen[ing.name]
                # Keep the one with more info
                if not existing.quantity and ing.quantity:
                    seen[ing.name] = ing
                if not existing.method and ing.method:
                    seen[ing.name].method = ing.method
            else:
                seen[ing.name] = ing

        return list(seen.values())

    def _annotate_health_flags(self, ingredients: List[Ingredient]) -> List[Ingredient]:
        """Flag ingredients as high-risk or healthy."""
        for ing in ingredients:
            name_lower = ing.name.lower()
            ing.is_high_risk = any(h in name_lower for h in HIGH_RISK)
            ing.is_healthy = any(h in name_lower for h in HEALTHY_MARKERS)
        return ingredients

    def _extract_all_methods(self, text: str) -> List[str]:
        """Extract all unique cooking methods mentioned in the text."""
        text_lower = text.lower()
        found = []
        for method in self.cfg.cooking_methods:
            if method.lower() in text_lower:
                found.append(method)
        return list(set(found))

    def _extract_servings(self, text: str) -> int:
        """Heuristically extract serving size from recipe text."""
        patterns = [
            r"serves?\s+(\d+)",
            r"(\d+)\s+servings?",
            r"makes?\s+(\d+)",
            r"for\s+(\d+)\s+people",
        ]
        for pattern in patterns:
            m = re.search(pattern, text.lower())
            if m:
                return int(m.group(1))

        return config.default_servings  # default


# ── Convenience function ──────────────────────────────────────

def extract_recipe(text: str) -> RecipeStructure:
    """
    One-shot convenience function to extract recipe structure from text.

    Args:
        text: Raw recipe text.

    Returns:
        RecipeStructure object.
    """
    extractor = RecipeExtractor()
    return extractor.extract(text)
