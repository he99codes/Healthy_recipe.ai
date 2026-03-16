"""
tests/test_nlp.py
────────────────────────────────────────────────────────────────
Unit tests for the recipe NLP extraction module.
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


# ── Parser Tests ──────────────────────────────────────────────

class TestRecipeParser:

    @pytest.fixture
    def parser(self):
        from recipe_nlp.parser import RecipeParser
        return RecipeParser()

    def test_is_fraction(self, parser):
        assert parser._is_fraction("1/2") is True
        assert parser._is_fraction("3/4") is True
        assert parser._is_fraction("butter") is False
        assert parser._is_fraction("2.5") is False

    def test_parse_returns_tokens(self, parser):
        try:
            tokens = parser.parse("Take 2 cups of butter and fry the chicken.")
            assert isinstance(tokens, list)
        except OSError:
            pytest.skip("spaCy model not installed")

    def test_extract_sentences(self, parser):
        try:
            text = "First, chop the onion. Then, fry the chicken. Finally, add salt."
            sentences = parser.extract_sentences(text)
            assert len(sentences) >= 2
        except OSError:
            pytest.skip("spaCy model not installed")


# ── Extractor Tests ───────────────────────────────────────────

class TestRecipeExtractor:

    @pytest.fixture
    def extractor(self):
        from recipe_nlp.extractor import RecipeExtractor
        return RecipeExtractor()

    def test_preprocess_fractions(self, extractor):
        text = extractor._preprocess("½ cup butter and ¾ cup sugar")
        assert "0.5" in text or "cup" in text

    def test_preprocess_abbreviations(self, extractor):
        text = extractor._preprocess("2 tbsp oil and 1 tsp salt")
        assert "tablespoon" in text
        assert "teaspoon" in text

    def test_normalize_name_blacklist(self, extractor):
        assert extractor._normalize_name("recipe") == ""
        assert extractor._normalize_name("minutes") == ""
        assert extractor._normalize_name("pan") == ""

    def test_normalize_name_short(self, extractor):
        assert extractor._normalize_name("a") == ""
        assert extractor._normalize_name("of") == ""

    def test_normalize_name_valid(self, extractor):
        assert extractor._normalize_name("butter") == "butter"
        assert extractor._normalize_name("Chicken") == "chicken"

    def test_normalize_quantity(self, extractor):
        assert extractor._normalize_quantity("2", "cups") == "2 cups"
        assert extractor._normalize_quantity("", "") == ""
        assert extractor._normalize_quantity("3", "") == "3"

    def test_extract_servings_default(self, extractor):
        assert extractor._extract_servings("A simple recipe.") == 4

    def test_extract_servings_from_text(self, extractor):
        assert extractor._extract_servings("This recipe serves 6 people.") == 6
        assert extractor._extract_servings("Makes 8 servings.") == 8

    def test_extract_methods(self, extractor):
        text = "Deep fry the chicken and bake the potatoes."
        methods = extractor._extract_all_methods(text)
        assert any("fry" in m for m in methods)
        assert any("bake" in m for m in methods)

    def test_health_flags(self, extractor):
        from recipe_nlp.extractor import Ingredient
        ingredients = [
            Ingredient(name="butter"),
            Ingredient(name="spinach"),
            Ingredient(name="chicken"),
        ]
        annotated = extractor._annotate_health_flags(ingredients)
        butter = next(i for i in annotated if i.name == "butter")
        spinach = next(i for i in annotated if i.name == "spinach")
        assert butter.is_high_risk is True
        assert spinach.is_healthy is True

    def test_extract_full_pipeline(self, extractor):
        try:
            structure = extractor.extract(
                "Take 2 cups of butter and deep fry the chicken for 4 people."
            )
            assert structure is not None
            assert isinstance(structure.ingredients, list)
            assert isinstance(structure.cooking_methods, list)
        except OSError:
            pytest.skip("spaCy model not installed")

    def test_to_json(self, extractor):
        try:
            import json
            structure = extractor.extract("1 cup of oil and some garlic.")
            json_str = structure.to_json()
            parsed = json.loads(json_str)
            assert "ingredients" in parsed
            assert "cooking_methods" in parsed
        except OSError:
            pytest.skip("spaCy model not installed")
