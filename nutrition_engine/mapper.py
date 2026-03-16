"""
nutrition_engine/mapper.py  +  nutrition_engine/aggregator.py
────────────────────────────────────────────────────────────────
Stage 3b: Nutrition Mapping & Aggregation

mapper.py:
  Maps each extracted ingredient to its nutritional profile per 100g,
  then scales by the quantity used in the recipe.

aggregator.py:
  Sums ingredient-level nutrition into a recipe-level nutritional
  profile, normalized per serving.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

from recipe_nlp.extractor import RecipeStructure, Ingredient
from nutrition_engine.usda_client import USDAClient
from utils.config import config, NutritionConfig
from utils.logger import logger


# ── Unit → Gram Conversion Table ─────────────────────────────
# Approximate gram equivalents for common measurement units.
# Varies by ingredient density, but this gives reasonable estimates.

UNIT_TO_GRAMS: Dict[str, float] = {
    # Volume (water-density baseline, adjusted per ingredient type)
    "cup": 240.0,
    "cups": 240.0,
    "tablespoon": 15.0,
    "tablespoons": 15.0,
    "tbsp": 15.0,
    "teaspoon": 5.0,
    "teaspoons": 5.0,
    "tsp": 5.0,
    "liter": 1000.0,
    "liters": 1000.0,
    "milliliter": 1.0,
    "milliliters": 1.0,
    "ml": 1.0,
    "fluid ounce": 30.0,
    "fl oz": 30.0,
    # Weight
    "gram": 1.0,
    "grams": 1.0,
    "g": 1.0,
    "kilogram": 1000.0,
    "kg": 1000.0,
    "ounce": 28.35,
    "ounces": 28.35,
    "oz": 28.35,
    "pound": 453.6,
    "pounds": 453.6,
    "lb": 453.6,
    "lbs": 453.6,
    # Count (approximate)
    "piece": 100.0,
    "pieces": 100.0,
    "slice": 30.0,
    "slices": 30.0,
    "clove": 5.0,
    "cloves": 5.0,
    "head": 150.0,
    "bunch": 100.0,
    "handful": 50.0,
    "can": 400.0,
    "cans": 400.0,
    "pinch": 0.5,
    "dash": 1.0,
    "": 100.0,  # Unknown unit → assume 100g
}

# Density correction factors for specific ingredients
# (relative to water density; oil is lighter, etc.)
INGREDIENT_DENSITY_CORRECTIONS: Dict[str, float] = {
    "butter": 0.96,
    "oil": 0.92,
    "olive oil": 0.92,
    "flour": 0.53,  # cups of flour are lighter than water
    "sugar": 0.85,
    "salt": 1.2,
    "oats": 0.4,
    "cheese": 0.85,
}


@dataclass
class IngredientNutrition:
    """Nutritional contribution of a single ingredient."""
    ingredient_name: str
    quantity_g: float                    # grams used in recipe
    nutrition_per_100g: Dict[str, float] = field(default_factory=dict)
    nutrition_total: Dict[str, float] = field(default_factory=dict)

    def compute_total(self):
        """Scale per-100g values to actual quantity used."""
        scale = self.quantity_g / 100.0
        self.nutrition_total = {
            k: round(v * scale, 2)
            for k, v in self.nutrition_per_100g.items()
        }


@dataclass
class RecipeNutrition:
    """Aggregated nutritional profile of a full recipe."""
    total: Dict[str, float] = field(default_factory=dict)
    per_serving: Dict[str, float] = field(default_factory=dict)
    servings: int = 4
    ingredient_breakdown: List[IngredientNutrition] = field(default_factory=list)

    # Derived features for ML model
    pct_calories_from_fat: float = 0.0
    pct_calories_from_protein: float = 0.0
    pct_calories_from_carbs: float = 0.0
    cooking_method_score: float = 0.0

    def to_feature_vector(self) -> Dict[str, float]:
        """
        Return a flat feature dict for the ML classifier.
        Uses per-serving values plus derived ratios.
        """
        feats = {}
        for k, v in self.per_serving.items():
            feats[k] = v
        feats["pct_calories_from_fat"] = self.pct_calories_from_fat
        feats["pct_calories_from_protein"] = self.pct_calories_from_protein
        feats["pct_calories_from_carbs"] = self.pct_calories_from_carbs
        feats["cooking_method_score"] = self.cooking_method_score
        return feats


class NutritionMapper:
    """
    Maps recipe ingredients to their nutritional profiles.

    For each ingredient:
    1. Query USDA (or cache) for nutrition per 100g
    2. Parse quantity string to grams
    3. Scale nutrition to actual quantity
    """

    def __init__(self, cfg: NutritionConfig = None):
        self.cfg = cfg or config.nutrition
        self.client = USDAClient(cfg)

    def map_ingredients(
        self, ingredients: List[Ingredient]
    ) -> List[IngredientNutrition]:
        """
        Map a list of ingredients to their nutritional profiles.

        Args:
            ingredients: List of Ingredient objects from RecipeExtractor.

        Returns:
            List of IngredientNutrition with scaled totals.
        """
        results = []
        for ing in ingredients:
            ing_nutrition = self._map_single(ing)
            results.append(ing_nutrition)
        return results

    def _map_single(self, ingredient: Ingredient) -> IngredientNutrition:
        """Map a single ingredient to its nutrition profile."""
        quantity_g = self._parse_quantity_to_grams(
            ingredient.quantity, ingredient.unit, ingredient.name
        )
        logger.debug(f"  {ingredient.name}: {quantity_g:.1f}g")

        per_100g = self.client.get_nutrition(ingredient.name)

        ing_nutrition = IngredientNutrition(
            ingredient_name=ingredient.name,
            quantity_g=quantity_g,
            nutrition_per_100g=per_100g,
        )
        ing_nutrition.compute_total()
        return ing_nutrition

    def _parse_quantity_to_grams(
        self, quantity_str: str, unit_str: str, food_name: str
    ) -> float:
        """
        Convert a quantity string (e.g., "2 cups") to grams.

        Args:
            quantity_str: The numeric quantity (may be fraction or decimal)
            unit_str: The unit (e.g., "cups", "grams")
            food_name: Ingredient name (for density correction)

        Returns:
            Estimated weight in grams.
        """
        # Parse numeric value
        num = self._parse_number(quantity_str)
        if num == 0.0:
            num = 1.0  # assume 1 unit if no quantity given

        # Get gram equivalent for unit
        unit_lower = unit_str.lower().strip() if unit_str else ""
        grams_per_unit = UNIT_TO_GRAMS.get(unit_lower, 100.0)

        # Apply ingredient density correction
        total_g = num * grams_per_unit
        for ingredient_key, correction in INGREDIENT_DENSITY_CORRECTIONS.items():
            if ingredient_key in food_name.lower():
                total_g *= correction
                break

        # Sanity clamp: between 0.5g and 3000g per ingredient
        return float(max(0.5, min(3000.0, total_g)))

    def _parse_number(self, s: str) -> float:
        """Parse a number string including fractions."""
        if not s:
            return 0.0
        s = s.strip()

        # Mixed number: "1 1/2"
        mixed = re.match(r"^(\d+)\s+(\d+)/(\d+)$", s)
        if mixed:
            whole, num, den = mixed.groups()
            return float(whole) + float(num) / float(den)

        # Fraction: "1/2"
        frac = re.match(r"^(\d+)/(\d+)$", s)
        if frac:
            num, den = frac.groups()
            return float(num) / float(den)

        # Regular float/int
        try:
            return float(s)
        except ValueError:
            return 0.0


class NutritionAggregator:
    """
    Aggregates per-ingredient nutrition into a recipe-level profile.

    Computes:
    - Total nutrition for the whole recipe
    - Per-serving nutrition
    - Macronutrient ratio breakdowns
    - Cooking method health score
    """

    def __init__(self, cfg: NutritionConfig = None):
        self.cfg = cfg or config.nutrition

    def aggregate(
        self,
        ingredient_nutritions: List[IngredientNutrition],
        servings: int,
        cooking_methods: List[str],
    ) -> RecipeNutrition:
        """
        Aggregate ingredient-level nutrition into recipe totals.

        Args:
            ingredient_nutritions: Output from NutritionMapper.
            servings: Number of servings this recipe makes.
            cooking_methods: List of cooking method strings.

        Returns:
            RecipeNutrition object.
        """
        nutrient_keys = self.cfg.nutrient_keys
        total = {k: 0.0 for k in nutrient_keys}

        for ing_nutr in ingredient_nutritions:
            for key in nutrient_keys:
                total[key] += ing_nutr.nutrition_total.get(key, 0.0)

        # Per-serving
        per_serving = {k: round(v / max(servings, 1), 1) for k, v in total.items()}

        # Macronutrient ratios (from per-serving calories)
        cals = per_serving.get("calories", 1.0) or 1.0
        pct_fat = round((per_serving.get("total_fat", 0) * 9 / cals) * 100, 1)
        pct_prot = round((per_serving.get("protein", 0) * 4 / cals) * 100, 1)
        pct_carb = round((per_serving.get("carbohydrates", 0) * 4 / cals) * 100, 1)

        # Cooking method aggregate score
        method_score = self._compute_method_score(cooking_methods)

        recipe_nutrition = RecipeNutrition(
            total={k: round(v, 1) for k, v in total.items()},
            per_serving=per_serving,
            servings=servings,
            ingredient_breakdown=ingredient_nutritions,
            pct_calories_from_fat=pct_fat,
            pct_calories_from_protein=pct_prot,
            pct_calories_from_carbs=pct_carb,
            cooking_method_score=method_score,
        )

        logger.info(
            f"Nutrition aggregated: {per_serving.get('calories', 0):.0f} kcal/serving, "
            f"fat={per_serving.get('total_fat', 0):.1f}g, "
            f"protein={per_serving.get('protein', 0):.1f}g"
        )

        return recipe_nutrition

    def _compute_method_score(self, methods: List[str]) -> float:
        """
        Compute an aggregate health score for cooking methods.
        Returns 0.0 (healthiest) to 1.0 (most unhealthy).
        """
        if not methods:
            return 0.3  # neutral default

        scores = []
        method_score_map = config.nlp.cooking_method_scores
        for method in methods:
            score = method_score_map.get(method.lower(), 0.3)
            scores.append(score)

        # Take the worst method's score (max penalty)
        return float(max(scores))
