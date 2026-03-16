"""
health_classifier/model.py
────────────────────────────────────────────────────────────────
Stage 4: Health Classification Model

Trains and runs a tabular ML classifier that predicts:
  - Healthy (score 7-10)
  - Moderately Healthy (score 4-7)
  - Unhealthy (score 0-4)

Uses XGBoost, LightGBM, or RandomForest (configurable).
Also supports a PyTorch MLP for neural network classification.
"""

from __future__ import annotations

import os
import joblib
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.pipeline import Pipeline

from utils.config import config, ClassifierConfig
from utils.logger import logger


# ── Label Encoding ────────────────────────────────────────────
LABEL_NAMES = ["Unhealthy", "Moderately Healthy", "Healthy"]
LABEL_TO_INT = {name: i for i, name in enumerate(LABEL_NAMES)}
INT_TO_LABEL = {i: name for i, name in enumerate(LABEL_NAMES)}

# Label emojis for display
LABEL_EMOJI = {
    "Healthy": "🟢",
    "Moderately Healthy": "🟡",
    "Unhealthy": "🔴",
}


# ── Feature Names ─────────────────────────────────────────────
FEATURE_NAMES = [
    "calories",
    "total_fat",
    "saturated_fat",
    "protein",
    "carbohydrates",
    "sugar",
    "fiber",
    "sodium",
    "pct_calories_from_fat",
    "pct_calories_from_protein",
    "pct_calories_from_carbs",
    "cooking_method_score",
]


class HealthClassifier:
    """
    Tabular ML model for recipe health classification.

    Supports: XGBoost, LightGBM, RandomForest
    Features: Nutritional values per serving + macronutrient ratios + cooking method score

    Usage:
        clf = HealthClassifier(model_type="xgboost")
        clf.train(X_train, y_train)
        label, score, proba = clf.predict(feature_dict)
    """

    def __init__(self, cfg: ClassifierConfig = None, model_type: str = None):
        self.cfg = cfg or config.classifier
        self.model_type = model_type or self.cfg.model_type
        self._model = None
        self._scaler = StandardScaler()
        self._is_fitted = False

    # ── Model Construction ────────────────────────────────────

    def _build_model(self):
        """Build the underlying ML model based on config."""
        mtype = self.model_type.lower()

        if mtype == "xgboost":
            try:
                from xgboost import XGBClassifier
                params = dict(self.cfg.xgb_params)
                params.pop("use_label_encoder", None)
                return XGBClassifier(**params)
            except ImportError:
                raise ImportError("xgboost not installed: pip install xgboost")

        elif mtype == "lightgbm":
            try:
                from lightgbm import LGBMClassifier
                return LGBMClassifier(**self.cfg.lgbm_params)
            except ImportError:
                raise ImportError("lightgbm not installed: pip install lightgbm")

        elif mtype in ("random_forest", "rf", "randomforest"):
            from sklearn.ensemble import RandomForestClassifier
            return RandomForestClassifier(**self.cfg.rf_params)

        else:
            raise ValueError(
                f"Unknown model type: '{mtype}'. "
                f"Choose from: xgboost, lightgbm, random_forest"
            )

    # ── Training ──────────────────────────────────────────────

    def train(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        eval_split: float = 0.2,
    ) -> Dict[str, Any]:
        """
        Train the classifier on labeled nutritional data.

        Args:
            X: DataFrame with feature columns (see FEATURE_NAMES).
            y: Series with string labels or integer class labels.
            eval_split: Fraction of data to hold out for evaluation.

        Returns:
            Dict with training metrics.
        """
        logger.info(f"Training {self.model_type} classifier on {len(X)} samples...")

        # Encode labels
        if y.dtype == object:
            y_encoded = y.map(LABEL_TO_INT)
        else:
            y_encoded = y

        # Feature scaling
        X_scaled = self._scaler.fit_transform(X[FEATURE_NAMES])

        # Train/test split
        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y_encoded, test_size=eval_split, random_state=42,
            stratify=y_encoded,
        )

        # Build and fit model
        self._model = self._build_model()
        self._model.fit(X_train, y_train)
        self._is_fitted = True

        # Evaluate
        y_pred = self._model.predict(X_test)
        report = classification_report(
            y_test, y_pred,
            target_names=LABEL_NAMES,
            output_dict=True,
        )

        # Cross-validation
        cv_scores = cross_val_score(
            self._build_model(), X_scaled, y_encoded,
            cv=5, scoring="accuracy",
        )

        metrics = {
            "test_accuracy": report["accuracy"],
            "cv_mean_accuracy": float(cv_scores.mean()),
            "cv_std": float(cv_scores.std()),
            "classification_report": report,
            "model_type": self.model_type,
            "n_samples": len(X),
            "n_features": len(FEATURE_NAMES),
        }

        logger.info(
            f"Training complete. "
            f"Test accuracy: {report['accuracy']:.3f}, "
            f"CV accuracy: {cv_scores.mean():.3f} ± {cv_scores.std():.3f}"
        )

        return metrics

    # ── Inference ─────────────────────────────────────────────

    def predict(
        self, features: Dict[str, float]
    ) -> Tuple[str, int, Dict[str, float]]:
        """
        Predict health label for a recipe.

        Args:
            features: Dict mapping feature names to values.
                      Must include all keys in FEATURE_NAMES.

        Returns:
            Tuple of:
            - label: "Healthy", "Moderately Healthy", or "Unhealthy"
            - health_score: 0-10 integer score
            - probabilities: Dict {label: probability}
        """
        if not self._is_fitted:
            # Auto-load from disk if available
            if not self.load():
                # Fall back to rule-based scoring
                logger.warning("No trained model found. Using rule-based scoring.")
                return self._rule_based_predict(features)

        X = self._features_to_array(features)
        X_scaled = self._scaler.transform(X)

        # Class probabilities — use model's actual class ordering
        proba_raw = self._model.predict_proba(X_scaled)[0]
        model_classes = list(self._model.classes_)  # sklearn sorts alphabetically

        # Build probability dict keyed by label name
        probabilities = {
            cls: round(float(p), 3)
            for cls, p in zip(model_classes, proba_raw)
        }

        # Predicted label
        label = model_classes[int(np.argmax(proba_raw))]

        # Reorder proba to match LABEL_NAMES order for score computation
        proba = np.array([probabilities.get(ln, 0.0) for ln in LABEL_NAMES])

        # Compute continuous health score (0-10)
        # Weighted sum: Unhealthy=0-4, Moderate=4-7, Healthy=7-10
        score = self._probabilities_to_score(proba)

        logger.info(
            f"Prediction: {label} (score={score}/10, "
            f"proba={probabilities})"
        )

        return label, score, probabilities

    def _probabilities_to_score(self, proba: np.ndarray) -> int:
        """
        Convert class probabilities to a 0-10 health score.

        Unhealthy class center: 2, Moderate: 5.5, Healthy: 8.5
        """
        centers = np.array([2.0, 5.5, 8.5])
        score = float(np.dot(proba, centers))
        return int(round(max(0, min(10, score))))

    def _features_to_array(self, features: Dict[str, float]):
        """Convert feature dict to DataFrame in correct column order (preserves feature names)."""
        import pandas as pd
        return pd.DataFrame({k: [features.get(k, 0.0)] for k in FEATURE_NAMES})

    # ── Rule-based Fallback ────────────────────────────────────

    def _rule_based_predict(
        self, features: Dict[str, float]
    ) -> Tuple[str, int, Dict[str, float]]:
        """
        Heuristic rule-based health scoring (no ML model needed).
        Used when no trained model is available.
        """
        daily = self.cfg.daily_recommended
        score = 10.0  # Start perfect, deduct penalties

        cals = features.get("calories", 0)
        sat_fat = features.get("saturated_fat", 0)
        sodium = features.get("sodium", 0)
        fiber = features.get("fiber", 0)
        sugar = features.get("sugar", 0)
        method_score = features.get("cooking_method_score", 0.3)

        # Calorie penalty
        if cals > daily["calories"] * 0.6:      score -= 2.5
        elif cals > daily["calories"] * 0.4:    score -= 1.5

        # Saturated fat penalty
        if sat_fat > daily["saturated_fat"] * 0.75:    score -= 2.5
        elif sat_fat > daily["saturated_fat"] * 0.5:   score -= 1.5

        # Sodium penalty
        if sodium > daily["sodium"] * 0.6:      score -= 1.5
        elif sodium > daily["sodium"] * 0.4:    score -= 0.8

        # Sugar penalty
        if sugar > daily["sugar"] * 0.6:        score -= 1.0

        # Fiber bonus
        if fiber >= 8:                          score += 1.0
        elif fiber >= 4:                        score += 0.5

        # Cooking method penalty
        score -= method_score * 2.0

        score = int(round(max(0, min(10, score))))

        if score >= 7:
            label, proba = "Healthy", {"Healthy": 0.8, "Moderately Healthy": 0.15, "Unhealthy": 0.05}
        elif score >= 4:
            label, proba = "Moderately Healthy", {"Healthy": 0.2, "Moderately Healthy": 0.65, "Unhealthy": 0.15}
        else:
            label, proba = "Unhealthy", {"Healthy": 0.05, "Moderately Healthy": 0.2, "Unhealthy": 0.75}

        return label, score, proba

    # ── Persistence ───────────────────────────────────────────

    def save(self) -> bool:
        """Save model and scaler to disk."""
        if not self._is_fitted:
            logger.warning("Cannot save: model not fitted yet.")
            return False
        try:
            self.cfg.model_path.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(self._model, self.cfg.model_path)
            joblib.dump(self._scaler, self.cfg.scaler_path)
            logger.info(f"Model saved to {self.cfg.model_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save model: {e}")
            return False

    def load(self) -> bool:
        """Load model and scaler from disk."""
        try:
            if not self.cfg.model_path.exists():
                return False
            self._model = joblib.load(self.cfg.model_path)
            self._scaler = joblib.load(self.cfg.scaler_path)
            self._is_fitted = True
            logger.info(f"Model loaded from {self.cfg.model_path}")
            return True
        except Exception as e:
            logger.warning(f"Could not load model: {e}")
            return False

    @property
    def feature_importances(self) -> Optional[Dict[str, float]]:
        """Return feature importance dict (if available)."""
        if not self._is_fitted or self._model is None:
            return None
        if hasattr(self._model, "feature_importances_"):
            imps = self._model.feature_importances_
            return dict(zip(FEATURE_NAMES, imps.tolist()))
        return None
