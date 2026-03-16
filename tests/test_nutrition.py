"""
tests/test_nutrition.py
────────────────────────────────────────────────────────────────
Unit tests for the nutrition engine (USDA client, mapper, aggregator).
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from nutrition_engine.usda_client import USDAClient, FALLBACK_NUTRITION_DB, NutritionCache
from nutrition_engine.mapper import (
    NutritionMapper, NutritionAggregator,
    UNIT_TO_GRAMS, IngredientNutrition,
)
from recipe_nlp.extractor import Ingredient


# ── USDA Client Tests ─────────────────────────────────────────

class TestUSDAClient:

    @pytest.fixture
    def client(self, tmp_path):
        from utils.config import NutritionConfig
        cfg = NutritionConfig(cache_file=tmp_path / "test_cache.json", use_cache=True)
        return USDAClient(cfg)

    def test_fallback_returns_dict(self, client):
        result = client._fallback_nutrition("butter")
        assert isinstance(result, dict)
        assert "calories" in result
        assert result["calories"] > 0

    def test_fallback_unknown_food(self, client):
        result = client._fallback_nutrition("xyzunknownfood123")
        assert isinstance(result, dict)
        assert "calories" in result

    def test_known_food_from_db(self, client):
        butter = FALLBACK_NUTRITION_DB["butter"]
        assert butter["calories"] > 600
        assert butter["saturated_fat"] > 30

    def test_cache_stores_and_retrieves(self, tmp_path):
        cache = NutritionCache(tmp_path / "cache.json")
        data = {"calories": 200.0, "total_fat": 10.0}
        cache.set("test_food", data)
        assert "test_food" in cache
        assert cache.get("test_food")["calories"] == 200.0

    def test_cache_case_insensitive(self, tmp_path):
        cache = NutritionCache(tmp_path / "cache.json")
        cache.set("Butter", {"calories": 717.0})
        assert "butter" in cache
        assert "BUTTER" in cache

    def test_get_nutrition_uses_cache(self, client):
        # Pre-populate cache
        client._cache.set("butter", FALLBACK_NUTRITION_DB["butter"])
        result = client.get_nutrition("butter")
        assert result["calories"] == FALLBACK_NUTRITION_DB["butter"]["calories"]

    @patch("nutrition_engine.usda_client.requests.get")
    def test_api_call_on_cache_miss(self, mock_get, client):
        """Test that USDA API is called when item not in cache."""
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "foods": [{
                "fdcId": 12345,
                "description": "Test Food",
                "foodNutrients": [
                    {"nutrientId": 1008, "value": 300.0},  # calories
                    {"nutrientId": 1004, "value": 10.0},   # total fat
                    {"nutrientId": 1258, "value": 3.0},    # saturated fat
                    {"nutrientId": 1003, "value": 20.0},   # protein
                    {"nutrientId": 1005, "value": 35.0},   # carbs
                    {"nutrientId": 2000, "value": 5.0},    # sugar
                    {"nutrientId": 1079, "value": 8.0},    # fiber
                    {"nutrientId": 1093, "value": 400.0},  # sodium
                ]
            }]
        }
        mock_get.return_value = mock_response

        result = client.get_nutrition("test_food_xyz")
        assert result["calories"] == 300.0
        assert result["protein"] == 20.0
        assert result["fiber"] == 8.0


# ── Nutrition Mapper Tests ─────────────────────────────────────

class TestNutritionMapper:

    @pytest.fixture
    def mapper(self, tmp_path):
        from utils.config import NutritionConfig
        cfg = NutritionConfig(cache_file=tmp_path / "test_cache.json")
        return NutritionMapper(cfg)

    def test_parse_number_integer(self, mapper):
        assert mapper._parse_number("2") == 2.0
        assert mapper._parse_number("10") == 10.0

    def test_parse_number_float(self, mapper):
        assert mapper._parse_number("2.5") == 2.5

    def test_parse_number_fraction(self, mapper):
        assert mapper._parse_number("1/2") == 0.5
        assert mapper._parse_number("3/4") == 0.75

    def test_parse_number_mixed(self, mapper):
        assert mapper._parse_number("1 1/2") == 1.5
        assert mapper._parse_number("2 3/4") == 2.75

    def test_parse_number_empty(self, mapper):
        assert mapper._parse_number("") == 0.0
        assert mapper._parse_number(None) == 0.0

    def test_quantity_to_grams_weight_unit(self, mapper):
        g = mapper._parse_quantity_to_grams("100", "grams", "butter")
        assert abs(g - 100.0) < 1.0

    def test_quantity_to_grams_cup(self, mapper):
        g = mapper._parse_quantity_to_grams("1", "cup", "water")
        assert g == pytest.approx(240.0, rel=0.1)

    def test_quantity_to_grams_tablespoon(self, mapper):
        g = mapper._parse_quantity_to_grams("2", "tablespoon", "oil")
        assert g > 0  # ~27.6g with density correction

    def test_quantity_clamp_min(self, mapper):
        g = mapper._parse_quantity_to_grams("0", "", "butter")
        assert g >= 0.5

    def test_map_single_ingredient(self, mapper):
        ing = Ingredient(name="butter", quantity="2 cups", unit="cups", method="")
        result = mapper._map_single(ing)
        assert isinstance(result, IngredientNutrition)
        assert result.quantity_g > 0
        assert result.nutrition_per_100g.get("calories", 0) > 0
        assert result.nutrition_total.get("calories", 0) > 0

    def test_nutrition_total_scales_with_quantity(self, mapper):
        ing_small = Ingredient(name="butter", quantity="50", unit="grams")
        ing_large = Ingredient(name="butter", quantity="200", unit="grams")

        small = mapper._map_single(ing_small)
        large = mapper._map_single(ing_large)

        assert large.nutrition_total["calories"] > small.nutrition_total["calories"]


# ── Nutrition Aggregator Tests ─────────────────────────────────

class TestNutritionAggregator:

    @pytest.fixture
    def aggregator(self):
        return NutritionAggregator()

    def _make_ing_nutrition(self, name: str, calories: float, fat: float) -> IngredientNutrition:
        ing = IngredientNutrition(
            ingredient_name=name,
            quantity_g=100.0,
            nutrition_per_100g={
                "calories": calories, "total_fat": fat, "saturated_fat": fat * 0.4,
                "protein": 10.0, "carbohydrates": 20.0, "sugar": 5.0,
                "fiber": 3.0, "sodium": 200.0,
            }
        )
        ing.compute_total()
        return ing

    def test_aggregate_sums_correctly(self, aggregator):
        ing1 = self._make_ing_nutrition("butter", 700, 80)
        ing2 = self._make_ing_nutrition("chicken", 250, 15)

        result = aggregator.aggregate([ing1, ing2], servings=4, cooking_methods=[])

        assert result.total["calories"] == pytest.approx(950.0, rel=0.01)
        assert result.per_serving["calories"] == pytest.approx(237.5, rel=0.01)

    def test_aggregate_per_serving(self, aggregator):
        ing = self._make_ing_nutrition("test", 800, 40)
        result = aggregator.aggregate([ing], servings=4, cooking_methods=[])
        assert result.per_serving["calories"] == pytest.approx(200.0, rel=0.01)

    def test_aggregate_single_serving(self, aggregator):
        ing = self._make_ing_nutrition("test", 600, 30)
        result = aggregator.aggregate([ing], servings=1, cooking_methods=[])
        assert result.per_serving["calories"] == result.total["calories"]

    def test_cooking_method_score_deep_fry(self, aggregator):
        ing = self._make_ing_nutrition("chicken", 250, 15)
        result = aggregator.aggregate([ing], servings=4, cooking_methods=["deep-fried"])
        assert result.cooking_method_score >= 0.8

    def test_cooking_method_score_steamed(self, aggregator):
        ing = self._make_ing_nutrition("broccoli", 34, 0.4)
        result = aggregator.aggregate([ing], servings=4, cooking_methods=["steamed"])
        assert result.cooking_method_score <= 0.2

    def test_feature_vector_complete(self, aggregator):
        ing = self._make_ing_nutrition("test", 400, 20)
        result = aggregator.aggregate([ing], servings=4, cooking_methods=["baked"])
        features = result.to_feature_vector()

        from health_classifier.model import FEATURE_NAMES
        for feat in FEATURE_NAMES:
            assert feat in features, f"Missing feature: {feat}"
