"""
nutrition_engine/usda_client.py
────────────────────────────────────────────────────────────────
Stage 3a: USDA FoodData Central API Client

Fetches nutritional data for food items from the USDA FoodData Central API.
Implements caching to minimize API calls and handle rate limits.

API Docs: https://fdc.nal.usda.gov/api-guide.html
Free API key: https://fdc.nal.usda.gov/api-key-signup.html
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode

import requests

from utils.config import config, NutritionConfig
from utils.logger import logger


# ── Nutrient ID → Key Mapping (USDA nutrient IDs) ─────────────
USDA_NUTRIENT_ID_MAP = {
    1008: "calories",           # Energy (kcal)
    1004: "total_fat",          # Total lipid (fat) (g)
    1258: "saturated_fat",      # Fatty acids, total saturated (g)
    1003: "protein",            # Protein (g)
    1005: "carbohydrates",      # Carbohydrate, by difference (g)
    2000: "sugar",              # Sugars, total including NLEA (g)
    1079: "fiber",              # Fiber, total dietary (g)
    1093: "sodium",             # Sodium, Na (mg)
}

# Fallback: nutrient name substring matching
NUTRIENT_NAME_MAP = {
    "energy": "calories",
    "total lipid": "total_fat",
    "fatty acids, total saturated": "saturated_fat",
    "protein": "protein",
    "carbohydrate": "carbohydrates",
    "sugars, total": "sugar",
    "fiber, total dietary": "fiber",
    "sodium": "sodium",
}


class NutritionCache:
    """Simple JSON file-based cache for USDA API responses."""

    def __init__(self, cache_file: Path):
        self.cache_file = cache_file
        self._data: Dict[str, Any] = {}
        self._load()

    def _load(self):
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    self._data = json.load(f)
                logger.debug(f"Loaded {len(self._data)} cached nutrition entries.")
            except (json.JSONDecodeError, IOError):
                self._data = {}

    def _save(self):
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_file, "w") as f:
            json.dump(self._data, f, indent=2)

    def get(self, key: str) -> Optional[Dict]:
        return self._data.get(key.lower().strip())

    def set(self, key: str, value: Dict):
        self._data[key.lower().strip()] = value
        self._save()

    def __contains__(self, key: str) -> bool:
        return key.lower().strip() in self._data


class USDAClient:
    """
    Client for the USDA FoodData Central REST API.

    Searches for food items by name and retrieves their nutritional
    composition per 100g. Implements:
    - Local JSON caching
    - Rate limiting (max 3 requests/second)
    - Fuzzy food matching
    - Fallback to estimated values for unknown foods

    Usage:
        client = USDAClient()
        nutrition = client.get_nutrition("butter")
        # → {"calories": 717, "total_fat": 81.1, "saturated_fat": 51.4, ...}
    """

    def __init__(self, cfg: NutritionConfig = None):
        self.cfg = cfg or config.nutrition
        self._cache = NutritionCache(self.cfg.cache_file) if self.cfg.use_cache else None
        self._last_request_time = 0.0
        self._min_request_interval = 0.35  # ~3 req/sec

    def get_nutrition(self, food_name: str) -> Dict[str, float]:
        """
        Get nutrition data per 100g for a food item.

        Args:
            food_name: Common name of the food ingredient.

        Returns:
            Dict with keys: calories, total_fat, saturated_fat,
            protein, carbohydrates, sugar, fiber, sodium.
            Values are per 100g.
        """
        food_name = food_name.strip().lower()

        # Check cache first
        if self._cache and food_name in self._cache:
            logger.debug(f"Cache hit: {food_name}")
            return self._cache.get(food_name)

        # Try USDA API
        try:
            nutrition = self._fetch_from_usda(food_name)
        except Exception as e:
            logger.warning(f"USDA API failed for '{food_name}': {e}. Using fallback.")
            nutrition = self._fallback_nutrition(food_name)

        # Store in cache
        if self._cache:
            self._cache.set(food_name, nutrition)

        return nutrition

    def _rate_limit(self):
        """Enforce rate limiting."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self._min_request_interval:
            time.sleep(self._min_request_interval - elapsed)
        self._last_request_time = time.time()

    def _fetch_from_usda(self, food_name: str) -> Dict[str, float]:
        """Query USDA FoodData Central search API."""
        self._rate_limit()

        search_url = f"{self.cfg.usda_base_url}/foods/search"
        params = {
            "query": food_name,
            "api_key": self.cfg.usda_api_key,
            "pageSize": 5,
            "dataType": "Foundation,SR Legacy",  # Prefer raw/basic foods
        }

        resp = requests.get(search_url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        foods = data.get("foods", [])
        if not foods:
            logger.warning(f"No USDA results for '{food_name}'")
            return self._fallback_nutrition(food_name)

        # Take the best match (first result)
        best_food = foods[0]
        logger.debug(
            f"USDA match for '{food_name}': '{best_food.get('description', '')}' "
            f"(fdcId={best_food.get('fdcId')})"
        )

        return self._parse_nutrients(best_food)

    def _parse_nutrients(self, food_data: Dict) -> Dict[str, float]:
        """Parse nutrient list from USDA food data response."""
        result = {k: 0.0 for k in self.cfg.nutrient_keys}

        nutrients = food_data.get("foodNutrients", [])

        for nutrient in nutrients:
            # Try matching by nutrient ID
            nutrient_id = nutrient.get("nutrientId", 0)
            if nutrient_id in USDA_NUTRIENT_ID_MAP:
                key = USDA_NUTRIENT_ID_MAP[nutrient_id]
                result[key] = float(nutrient.get("value", 0.0))
                continue

            # Try matching by nutrient name substring
            name = nutrient.get("nutrientName", "").lower()
            for substr, key in NUTRIENT_NAME_MAP.items():
                if substr in name:
                    result[key] = float(nutrient.get("value", 0.0))
                    break

        return result

    def _fallback_nutrition(self, food_name: str) -> Dict[str, float]:
        """
        Provide estimated nutritional values when API is unavailable.
        Uses a built-in lookup table of common ingredients.
        """
        return FALLBACK_NUTRITION_DB.get(
            food_name,
            # Generic "unknown food" defaults
            {
                "calories": 150.0, "total_fat": 5.0, "saturated_fat": 1.5,
                "protein": 5.0, "carbohydrates": 20.0, "sugar": 3.0,
                "fiber": 2.0, "sodium": 100.0,
            }
        )


# ── Built-in Fallback Nutrition Database ──────────────────────
# Values are per 100g. Sourced from USDA FoodData Central.

FALLBACK_NUTRITION_DB: Dict[str, Dict[str, float]] = {
    "butter": {
        "calories": 717, "total_fat": 81.1, "saturated_fat": 51.4,
        "protein": 0.85, "carbohydrates": 0.06, "sugar": 0.06,
        "fiber": 0.0, "sodium": 714,
    },
    "chicken": {
        "calories": 239, "total_fat": 13.6, "saturated_fat": 3.8,
        "protein": 27.3, "carbohydrates": 0.0, "sugar": 0.0,
        "fiber": 0.0, "sodium": 82,
    },
    "olive oil": {
        "calories": 884, "total_fat": 100.0, "saturated_fat": 13.8,
        "protein": 0.0, "carbohydrates": 0.0, "sugar": 0.0,
        "fiber": 0.0, "sodium": 2,
    },
    "flour": {
        "calories": 364, "total_fat": 1.0, "saturated_fat": 0.16,
        "protein": 10.3, "carbohydrates": 76.3, "sugar": 0.27,
        "fiber": 2.7, "sodium": 2,
    },
    "sugar": {
        "calories": 387, "total_fat": 0.0, "saturated_fat": 0.0,
        "protein": 0.0, "carbohydrates": 99.98, "sugar": 99.8,
        "fiber": 0.0, "sodium": 1,
    },
    "heavy cream": {
        "calories": 345, "total_fat": 37.0, "saturated_fat": 23.0,
        "protein": 2.1, "carbohydrates": 2.8, "sugar": 2.8,
        "fiber": 0.0, "sodium": 38,
    },
    "egg": {
        "calories": 143, "total_fat": 9.5, "saturated_fat": 3.1,
        "protein": 12.6, "carbohydrates": 0.72, "sugar": 0.37,
        "fiber": 0.0, "sodium": 142,
    },
    "milk": {
        "calories": 61, "total_fat": 3.3, "saturated_fat": 1.9,
        "protein": 3.2, "carbohydrates": 4.8, "sugar": 5.0,
        "fiber": 0.0, "sodium": 44,
    },
    "cheese": {
        "calories": 402, "total_fat": 33.1, "saturated_fat": 20.8,
        "protein": 25.0, "carbohydrates": 1.3, "sugar": 0.5,
        "fiber": 0.0, "sodium": 621,
    },
    "salt": {
        "calories": 0, "total_fat": 0.0, "saturated_fat": 0.0,
        "protein": 0.0, "carbohydrates": 0.0, "sugar": 0.0,
        "fiber": 0.0, "sodium": 38758,
    },
    "garlic": {
        "calories": 149, "total_fat": 0.5, "saturated_fat": 0.09,
        "protein": 6.4, "carbohydrates": 33.1, "sugar": 1.0,
        "fiber": 2.1, "sodium": 17,
    },
    "onion": {
        "calories": 40, "total_fat": 0.1, "saturated_fat": 0.04,
        "protein": 1.1, "carbohydrates": 9.3, "sugar": 4.2,
        "fiber": 1.7, "sodium": 4,
    },
    "tomato": {
        "calories": 18, "total_fat": 0.2, "saturated_fat": 0.03,
        "protein": 0.88, "carbohydrates": 3.9, "sugar": 2.6,
        "fiber": 1.2, "sodium": 5,
    },
    "spinach": {
        "calories": 23, "total_fat": 0.4, "saturated_fat": 0.06,
        "protein": 2.9, "carbohydrates": 3.6, "sugar": 0.42,
        "fiber": 2.2, "sodium": 79,
    },
    "broccoli": {
        "calories": 34, "total_fat": 0.4, "saturated_fat": 0.04,
        "protein": 2.8, "carbohydrates": 6.6, "sugar": 1.7,
        "fiber": 2.6, "sodium": 33,
    },
    "salmon": {
        "calories": 208, "total_fat": 13.4, "saturated_fat": 3.1,
        "protein": 20.4, "carbohydrates": 0.0, "sugar": 0.0,
        "fiber": 0.0, "sodium": 59,
    },
    "rice": {
        "calories": 130, "total_fat": 0.3, "saturated_fat": 0.08,
        "protein": 2.7, "carbohydrates": 28.2, "sugar": 0.05,
        "fiber": 0.4, "sodium": 1,
    },
    "oats": {
        "calories": 389, "total_fat": 6.9, "saturated_fat": 1.2,
        "protein": 16.9, "carbohydrates": 66.3, "sugar": 0.99,
        "fiber": 10.6, "sodium": 2,
    },
    "bacon": {
        "calories": 541, "total_fat": 45.0, "saturated_fat": 15.1,
        "protein": 37.0, "carbohydrates": 1.4, "sugar": 0.0,
        "fiber": 0.0, "sodium": 1717,
    },
    "avocado": {
        "calories": 160, "total_fat": 14.7, "saturated_fat": 2.1,
        "protein": 2.0, "carbohydrates": 8.5, "sugar": 0.66,
        "fiber": 6.7, "sodium": 7,
    },
    "lentil": {
        "calories": 116, "total_fat": 0.4, "saturated_fat": 0.05,
        "protein": 9.0, "carbohydrates": 20.1, "sugar": 1.8,
        "fiber": 7.9, "sodium": 2,
    },
    "oil": {
        "calories": 884, "total_fat": 100.0, "saturated_fat": 14.0,
        "protein": 0.0, "carbohydrates": 0.0, "sugar": 0.0,
        "fiber": 0.0, "sodium": 0,
    },
    "cream": {
        "calories": 345, "total_fat": 37.0, "saturated_fat": 23.0,
        "protein": 2.1, "carbohydrates": 2.8, "sugar": 2.8,
        "fiber": 0.0, "sodium": 38,
    },
}
