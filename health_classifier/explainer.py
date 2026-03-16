"""
health_classifier/explainer.py
────────────────────────────────────────────────────────────────
Stage 5: Explainability via SHAP

Generates human-readable explanations for why a recipe was
classified as healthy or unhealthy.

Uses SHAP (SHapley Additive exPlanations) to compute feature
contributions and translates them into natural language.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from health_classifier.model import HealthClassifier, FEATURE_NAMES, LABEL_EMOJI
from utils.config import config
from utils.logger import logger


# ── Human-readable feature descriptions ───────────────────────
FEATURE_DESCRIPTIONS = {
    "calories":                 "calories per serving",
    "total_fat":                "total fat (g)",
    "saturated_fat":            "saturated fat (g)",
    "protein":                  "protein (g)",
    "carbohydrates":            "carbohydrates (g)",
    "sugar":                    "sugar (g)",
    "fiber":                    "dietary fiber (g)",
    "sodium":                   "sodium (mg)",
    "pct_calories_from_fat":    "percentage of calories from fat (%)",
    "pct_calories_from_protein":"percentage of calories from protein (%)",
    "pct_calories_from_carbs":  "percentage of calories from carbs (%)",
    "cooking_method_score":     "cooking method healthiness",
}

# Whether higher values are good or bad for health
FEATURE_DIRECTION = {
    "calories":                  "bad",
    "total_fat":                 "bad",
    "saturated_fat":             "bad",
    "protein":                   "good",
    "carbohydrates":             "neutral",
    "sugar":                     "bad",
    "fiber":                     "good",
    "sodium":                    "bad",
    "pct_calories_from_fat":     "bad",
    "pct_calories_from_protein": "good",
    "pct_calories_from_carbs":   "neutral",
    "cooking_method_score":      "bad",
}

# Daily recommended values for context
DAILY_REF = config.classifier.daily_recommended


@dataclass
class ExplanationItem:
    """A single explanation bullet point."""
    feature: str
    value: float
    shap_value: float       # SHAP contribution to prediction
    direction: str          # "positive" or "negative" (effect on health)
    severity: str           # "critical", "high", "moderate", "low"
    message: str            # Human-readable explanation


@dataclass
class Explanation:
    """Complete explanation for a recipe health prediction."""
    label: str
    score: int
    probabilities: Dict[str, float]
    items: List[ExplanationItem] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    cooking_method_note: str = ""

    def format_terminal(self) -> str:
        """Format explanation for terminal display."""
        emoji = LABEL_EMOJI.get(self.label, "⚪")
        lines = [
            "",
            "════════════════════════════════════════",
            f"  {emoji} Health Score: {self.score}/10",
            f"  Prediction: {self.label.upper()}",
            "════════════════════════════════════════",
            "",
            "🔍 Key Factors:",
        ]

        for item in self.items:
            icon = "✗" if item.direction == "negative" else "✓"
            lines.append(f"  {icon} {item.message}")

        if self.cooking_method_note:
            lines.append(f"  ⚠  {self.cooking_method_note}")

        if self.suggestions:
            lines.append("")
            lines.append("💡 Suggestions:")
            for s in self.suggestions:
                lines.append(f"  → {s}")

        lines.append("")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "score": self.score,
            "probabilities": self.probabilities,
            "factors": [
                {
                    "feature": i.feature,
                    "value": i.value,
                    "shap": i.shap_value,
                    "message": i.message,
                    "direction": i.direction,
                }
                for i in self.items
            ],
            "suggestions": self.suggestions,
        }


class RecipeExplainer:
    """
    SHAP-based explainability for the health classifier.

    When SHAP is available, uses TreeExplainer for tree-based models.
    Falls back to feature-importance-based explanation otherwise.
    """

    def __init__(self, classifier: HealthClassifier):
        self.classifier = classifier
        self._shap_explainer = None

    def _get_shap_explainer(self):
        """Lazy-build SHAP explainer."""
        if self._shap_explainer is None and self.classifier._is_fitted:
            try:
                import shap
                model = self.classifier._model
                self._shap_explainer = shap.TreeExplainer(model)
                logger.debug("SHAP TreeExplainer initialized.")
            except (ImportError, Exception) as e:
                logger.warning(f"SHAP not available: {e}. Using feature importance fallback.")
        return self._shap_explainer

    def explain(
        self,
        features: Dict[str, float],
        label: str,
        score: int,
        probabilities: Dict[str, float],
    ) -> Explanation:
        """
        Generate an explanation for a prediction.

        Args:
            features: Feature dict used for prediction.
            label: Predicted label string.
            score: Health score (0-10).
            probabilities: Class probability dict.

        Returns:
            Explanation object with human-readable items.
        """
        # Compute SHAP values or use feature importance
        shap_values = self._compute_shap_values(features)

        # Build explanation items
        items = self._build_items(features, shap_values)

        # Sort: most impactful first
        items.sort(key=lambda x: abs(x.shap_value), reverse=True)
        items = items[:6]  # Top 6 factors

        # Generate suggestions
        suggestions = self._generate_suggestions(features, label)

        # Cooking method note
        method_score = features.get("cooking_method_score", 0.3)
        cooking_note = self._cooking_method_note(method_score)

        return Explanation(
            label=label,
            score=score,
            probabilities=probabilities,
            items=items,
            suggestions=suggestions,
            cooking_method_note=cooking_note,
        )

    def _compute_shap_values(
        self, features: Dict[str, float]
    ) -> Dict[str, float]:
        """Compute SHAP values for each feature."""
        explainer = self._get_shap_explainer()

        if explainer is not None:
            try:
                import shap
                feature_array = np.array(
                    [[features.get(k, 0.0) for k in FEATURE_NAMES]]
                )
                X_scaled = self.classifier._scaler.transform(feature_array)
                shap_vals = explainer.shap_values(X_scaled)

                # For multiclass, sum absolute contributions across classes
                if isinstance(shap_vals, list):
                    combined = np.mean(np.abs(shap_vals), axis=0)[0]
                else:
                    combined = np.abs(shap_vals)[0]

                return dict(zip(FEATURE_NAMES, combined.tolist()))

            except Exception as e:
                logger.warning(f"SHAP computation failed: {e}. Using fallback.")

        # Fallback: use rule-based importance scores
        return self._rule_based_importance(features)

    def _rule_based_importance(
        self, features: Dict[str, float]
    ) -> Dict[str, float]:
        """
        Estimate feature importance without SHAP.
        Based on how far each value deviates from healthy recommendations.
        """
        importances = {}

        for key in FEATURE_NAMES:
            val = features.get(key, 0.0)
            ref = DAILY_REF.get(key)

            if ref is None or ref == 0:
                importances[key] = 0.1
                continue

            # For "bad" features: higher deviation = higher importance
            if FEATURE_DIRECTION.get(key) == "bad":
                importances[key] = min(3.0, (val / ref) * 1.5)
            elif FEATURE_DIRECTION.get(key) == "good":
                importances[key] = min(3.0, max(0, (1 - val / ref) * 1.5))
            else:
                importances[key] = 0.2

        return importances

    def _build_items(
        self,
        features: Dict[str, float],
        shap_values: Dict[str, float],
    ) -> List[ExplanationItem]:
        """Build explanation items for each feature."""
        items = []

        for feat_key in FEATURE_NAMES:
            val = features.get(feat_key, 0.0)
            shap_val = shap_values.get(feat_key, 0.0)
            feat_dir = FEATURE_DIRECTION.get(feat_key, "neutral")

            message, direction, severity = self._generate_message(feat_key, val, feat_dir)

            items.append(ExplanationItem(
                feature=feat_key,
                value=val,
                shap_value=shap_val,
                direction=direction,
                severity=severity,
                message=message,
            ))

        return items

    def _generate_message(
        self, feature: str, value: float, feature_dir: str
    ) -> Tuple[str, str, str]:
        """Generate a natural language message for a feature value."""
        desc = FEATURE_DESCRIPTIONS.get(feature, feature)
        ref = DAILY_REF.get(feature, 1.0) or 1.0
        pct_of_daily = (value / ref) * 100 if feature not in ["cooking_method_score"] else None

        # Cooking method special case
        if feature == "cooking_method_score":
            if value >= 0.8:
                return (
                    f"Deep frying method detected — significantly increases fat and calorie content",
                    "negative", "critical"
                )
            elif value >= 0.5:
                return (
                    f"Frying or pan-frying detected — adds extra fat",
                    "negative", "high"
                )
            elif value <= 0.2:
                return (
                    f"Healthy cooking method (steaming/boiling/grilling) detected",
                    "positive", "low"
                )
            else:
                return (f"Cooking method has moderate health impact", "neutral", "low")

        # Macronutrient percentage special cases
        if feature == "pct_calories_from_fat":
            if value > 45:
                return (f"{value:.0f}% of calories from fat — very high (target: <35%)", "negative", "critical")
            elif value > 35:
                return (f"{value:.0f}% of calories from fat — above recommended", "negative", "moderate")
            else:
                return (f"{value:.0f}% of calories from fat — within healthy range", "positive", "low")

        if feature == "pct_calories_from_protein":
            if value >= 20:
                return (f"High protein content ({value:.0f}% of calories)", "positive", "low")
            elif value < 10:
                return (f"Low protein ({value:.0f}% of calories)", "negative", "moderate")
            else:
                return (f"Adequate protein ({value:.0f}% of calories)", "positive", "low")

        if feature == "pct_calories_from_carbs":
            return (f"{value:.0f}% of calories from carbohydrates", "neutral", "low")

        # Standard nutrient handling
        if feature_dir == "bad":
            if pct_of_daily > 80:
                sev = "critical"
                direction = "negative"
                msg = f"Very high {desc}: {value:.1f} ({pct_of_daily:.0f}% of daily recommended)"
            elif pct_of_daily > 50:
                sev = "high"
                direction = "negative"
                msg = f"High {desc}: {value:.1f} ({pct_of_daily:.0f}% of daily recommended)"
            elif pct_of_daily > 25:
                sev = "moderate"
                direction = "negative"
                msg = f"Moderate {desc}: {value:.1f}"
            else:
                sev = "low"
                direction = "positive"
                msg = f"Low {desc}: {value:.1f} ✓"

        elif feature_dir == "good":
            if pct_of_daily >= 30:
                sev = "low"
                direction = "positive"
                msg = f"Good {desc}: {value:.1f} ({pct_of_daily:.0f}% of daily goal)"
            elif pct_of_daily >= 15:
                sev = "moderate"
                direction = "positive"
                msg = f"Adequate {desc}: {value:.1f}"
            else:
                sev = "high"
                direction = "negative"
                msg = f"Low {desc}: {value:.1f} (only {pct_of_daily:.0f}% of daily goal)"
        else:
            sev = "low"
            direction = "neutral"
            msg = f"{desc}: {value:.1f}"

        return msg, direction, sev

    def _generate_suggestions(
        self, features: Dict[str, float], label: str
    ) -> List[str]:
        """Generate actionable improvement suggestions."""
        if label == "Healthy":
            return ["Great job! Keep up these healthy cooking habits."]

        suggestions = []
        daily = DAILY_REF

        if features.get("saturated_fat", 0) > daily["saturated_fat"] * 0.5:
            suggestions.append(
                "Replace butter/cream with olive oil or Greek yogurt to reduce saturated fat"
            )
        if features.get("calories", 0) > daily["calories"] * 0.5:
            suggestions.append(
                "Reduce portion size or replace high-calorie ingredients with vegetables"
            )
        if features.get("sodium", 0) > daily["sodium"] * 0.5:
            suggestions.append(
                "Use herbs and spices instead of salt; rinse canned foods"
            )
        if features.get("fiber", 0) < 5:
            suggestions.append(
                "Add beans, lentils, or vegetables to boost fiber content"
            )
        if features.get("sugar", 0) > daily["sugar"] * 0.4:
            suggestions.append(
                "Reduce sugar; try natural sweeteners like dates or reduce quantity by 25%"
            )
        if features.get("cooking_method_score", 0) >= 0.6:
            suggestions.append(
                "Try baking, grilling, or steaming instead of frying"
            )
        if features.get("protein", 0) < 10:
            suggestions.append(
                "Add lean protein sources like chicken breast, fish, legumes, or tofu"
            )

        return suggestions[:4]  # Top 4 suggestions

    def _cooking_method_note(self, method_score: float) -> str:
        if method_score >= 0.8:
            return "⚠ Deep frying significantly increases calorie and fat content"
        elif method_score >= 0.5:
            return "Frying adds extra calories; consider a healthier cooking method"
        return ""
