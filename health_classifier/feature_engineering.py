"""
health_classifier/feature_engineering.py
────────────────────────────────────────────────────────────────
Feature Engineering

Converts a RecipeNutrition object into a flat feature vector
ready for the ML classifier. Also computes the health label
from nutritional guidelines for training data generation.
"""

from __future__ import annotations

from typing import Dict, List, Tuple
import pandas as pd
import numpy as np

from nutrition_engine.mapper import RecipeNutrition
from health_classifier.model import FEATURE_NAMES
from utils.config import config
from utils.logger import logger


class FeatureEngineer:
    """
    Transforms RecipeNutrition into ML-ready features.

    Features computed:
    - Raw nutritional values (per serving)
    - Macronutrient ratios (% calories from fat/protein/carbs)
    - Cooking method health score
    - Derived ratio features
    """

    def __init__(self):
        self.daily = config.classifier.daily_recommended

    def extract(self, nutrition: RecipeNutrition) -> Dict[str, float]:
        """
        Extract feature vector from a RecipeNutrition object.

        Args:
            nutrition: Aggregated recipe nutrition data.

        Returns:
            Dict with all features in FEATURE_NAMES order.
        """
        ps = nutrition.per_serving

        features = {
            "calories":                 ps.get("calories", 0.0),
            "total_fat":                ps.get("total_fat", 0.0),
            "saturated_fat":            ps.get("saturated_fat", 0.0),
            "protein":                  ps.get("protein", 0.0),
            "carbohydrates":            ps.get("carbohydrates", 0.0),
            "sugar":                    ps.get("sugar", 0.0),
            "fiber":                    ps.get("fiber", 0.0),
            "sodium":                   ps.get("sodium", 0.0),
            "pct_calories_from_fat":    nutrition.pct_calories_from_fat,
            "pct_calories_from_protein":nutrition.pct_calories_from_protein,
            "pct_calories_from_carbs":  nutrition.pct_calories_from_carbs,
            "cooking_method_score":     nutrition.cooking_method_score,
        }

        return features

    def to_dataframe(self, features: Dict[str, float]) -> pd.DataFrame:
        """Wrap feature dict in a properly ordered DataFrame."""
        row = {k: [features.get(k, 0.0)] for k in FEATURE_NAMES}
        return pd.DataFrame(row)

    def compute_rule_based_label(self, features: Dict[str, float]) -> str:
        """
        Assign a health label based on nutritional guidelines.
        Used to generate training labels for synthetic data.

        Returns: "Healthy", "Moderately Healthy", or "Unhealthy"
        """
        score = 10.0
        daily = self.daily

        cal = features.get("calories", 0)
        sat_fat = features.get("saturated_fat", 0)
        sodium = features.get("sodium", 0)
        fiber = features.get("fiber", 0)
        sugar = features.get("sugar", 0)
        method = features.get("cooking_method_score", 0.3)
        pct_fat = features.get("pct_calories_from_fat", 30)

        # Penalty scoring
        if cal > daily["calories"] * 0.7:       score -= 3.0
        elif cal > daily["calories"] * 0.45:    score -= 1.5

        if sat_fat > daily["saturated_fat"] * 0.8:     score -= 3.0
        elif sat_fat > daily["saturated_fat"] * 0.5:   score -= 1.5

        if sodium > daily["sodium"] * 0.7:      score -= 2.0
        elif sodium > daily["sodium"] * 0.45:   score -= 1.0

        if sugar > daily["sugar"] * 0.7:        score -= 1.5

        if pct_fat > 50:                        score -= 1.5
        elif pct_fat > 40:                      score -= 0.8

        # Bonus
        if fiber >= 8:                          score += 1.5
        elif fiber >= 4:                        score += 0.8

        score -= method * 2.0
        score = max(0.0, min(10.0, score))

        if score >= 7:
            return "Healthy"
        elif score >= 4:
            return "Moderately Healthy"
        else:
            return "Unhealthy"


def generate_synthetic_training_data(n_samples: int = 2000) -> pd.DataFrame:
    """
    Generate synthetic training data for the health classifier.

    In production, this would be replaced with real labeled recipe data
    (e.g., from Edamam API, Open Food Facts, or nutritionist-labeled datasets).

    Creates nutritionally realistic samples spanning all health categories.

    Args:
        n_samples: Number of training examples to generate.

    Returns:
        DataFrame with feature columns + "label" column.
    """
    logger.info(f"Generating {n_samples} synthetic training samples...")
    rng = np.random.default_rng(42)
    fe = FeatureEngineer()
    records = []

    # Define nutritional profiles for each health category
    # (mean, std) for each feature
    category_profiles = {
        "Healthy": {
            "calories": (350, 100),
            "total_fat": (10, 5),
            "saturated_fat": (2, 1.5),
            "protein": (25, 10),
            "carbohydrates": (45, 15),
            "sugar": (8, 5),
            "fiber": (12, 5),
            "sodium": (400, 150),
            "pct_calories_from_fat": (25, 8),
            "pct_calories_from_protein": (25, 8),
            "pct_calories_from_carbs": (50, 10),
            "cooking_method_score": (0.2, 0.1),
        },
        "Moderately Healthy": {
            "calories": (550, 150),
            "total_fat": (22, 8),
            "saturated_fat": (7, 3),
            "protein": (20, 8),
            "carbohydrates": (60, 20),
            "sugar": (18, 8),
            "fiber": (6, 3),
            "sodium": (800, 250),
            "pct_calories_from_fat": (35, 8),
            "pct_calories_from_protein": (18, 5),
            "pct_calories_from_carbs": (45, 10),
            "cooking_method_score": (0.45, 0.15),
        },
        "Unhealthy": {
            "calories": (900, 200),
            "total_fat": (55, 15),
            "saturated_fat": (25, 10),
            "protein": (18, 8),
            "carbohydrates": (70, 25),
            "sugar": (35, 15),
            "fiber": (2, 1.5),
            "sodium": (1800, 400),
            "pct_calories_from_fat": (55, 10),
            "pct_calories_from_protein": (12, 5),
            "pct_calories_from_carbs": (32, 10),
            "cooking_method_score": (0.75, 0.15),
        },
    }

    # Split samples across categories
    per_category = n_samples // 3
    counts = {"Healthy": per_category, "Moderately Healthy": per_category,
              "Unhealthy": n_samples - 2 * per_category}

    for label, count in counts.items():
        profile = category_profiles[label]

        for _ in range(count):
            row = {}
            for feat, (mean, std) in profile.items():
                val = rng.normal(mean, std)
                val = max(0.0, val)  # No negative values
                row[feat] = round(float(val), 2)

            # Use rule-based labeler to add label noise (more realistic)
            computed_label = fe.compute_rule_based_label(row)
            # Mix assigned + computed label for natural distribution
            final_label = label if rng.random() > 0.15 else computed_label
            row["label"] = final_label
            records.append(row)

    df = pd.DataFrame(records)

    # Shuffle
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)

    label_counts = df["label"].value_counts()
    logger.info(f"Generated dataset: {dict(label_counts)}")

    return df
