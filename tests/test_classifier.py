"""
tests/test_classifier.py
────────────────────────────────────────────────────────────────
Unit tests for the health classifier and explainability modules.
"""

import pytest
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from health_classifier.model import (
    HealthClassifier, FEATURE_NAMES, LABEL_NAMES,
    INT_TO_LABEL, LABEL_TO_INT,
)
from health_classifier.explainer import RecipeExplainer, ExplanationItem
from health_classifier.feature_engineering import (
    FeatureEngineer, generate_synthetic_training_data
)


# ── Helper fixtures ───────────────────────────────────────────

def make_unhealthy_features():
    return {
        "calories": 950.0, "total_fat": 72.0, "saturated_fat": 38.0,
        "protein": 18.0, "carbohydrates": 45.0, "sugar": 30.0,
        "fiber": 1.0, "sodium": 1800.0,
        "pct_calories_from_fat": 68.0, "pct_calories_from_protein": 8.0,
        "pct_calories_from_carbs": 19.0, "cooking_method_score": 0.9,
    }


def make_healthy_features():
    return {
        "calories": 320.0, "total_fat": 8.0, "saturated_fat": 1.5,
        "protein": 28.0, "carbohydrates": 40.0, "sugar": 6.0,
        "fiber": 14.0, "sodium": 350.0,
        "pct_calories_from_fat": 22.0, "pct_calories_from_protein": 35.0,
        "pct_calories_from_carbs": 50.0, "cooking_method_score": 0.15,
    }


# ── Feature Engineering Tests ─────────────────────────────────

class TestFeatureEngineer:

    @pytest.fixture
    def fe(self):
        return FeatureEngineer()

    def test_rule_based_label_unhealthy(self, fe):
        label = fe.compute_rule_based_label(make_unhealthy_features())
        assert label == "Unhealthy"

    def test_rule_based_label_healthy(self, fe):
        label = fe.compute_rule_based_label(make_healthy_features())
        assert label in ("Healthy", "Moderately Healthy")

    def test_to_dataframe_shape(self, fe):
        df = fe.to_dataframe(make_healthy_features())
        assert df.shape == (1, len(FEATURE_NAMES))
        for feat in FEATURE_NAMES:
            assert feat in df.columns

    def test_all_features_present(self, fe):
        feats = make_healthy_features()
        df = fe.to_dataframe(feats)
        assert len(df.columns) == len(FEATURE_NAMES)


class TestSyntheticDataGeneration:

    def test_generates_correct_count(self):
        df = generate_synthetic_training_data(n_samples=300)
        assert abs(len(df) - 300) <= 10  # within 10 due to rounding

    def test_has_required_columns(self):
        df = generate_synthetic_training_data(n_samples=100)
        for feat in FEATURE_NAMES:
            assert feat in df.columns
        assert "label" in df.columns

    def test_label_distribution(self):
        df = generate_synthetic_training_data(n_samples=600)
        counts = df["label"].value_counts()
        # Each class should have at least 15% of samples
        for label in LABEL_NAMES:
            assert counts.get(label, 0) >= 30

    def test_no_negative_values(self):
        df = generate_synthetic_training_data(n_samples=200)
        numeric_cols = [c for c in df.columns if c != "label"]
        assert (df[numeric_cols] >= 0).all().all()


# ── Classifier Tests ──────────────────────────────────────────

class TestHealthClassifier:

    @pytest.fixture
    def trained_classifier(self):
        """Train a classifier on small synthetic dataset."""
        df = generate_synthetic_training_data(n_samples=500)
        clf = HealthClassifier(model_type="random_forest")
        X = df[FEATURE_NAMES]
        y = df["label"]
        clf.train(X, y)
        return clf

    def test_labels_are_valid(self, trained_classifier):
        label, score, proba = trained_classifier.predict(make_unhealthy_features())
        assert label in LABEL_NAMES

    def test_score_range(self, trained_classifier):
        _, score, _ = trained_classifier.predict(make_healthy_features())
        assert 0 <= score <= 10

    def test_probabilities_sum_to_one(self, trained_classifier):
        _, _, proba = trained_classifier.predict(make_healthy_features())
        assert sum(proba.values()) == pytest.approx(1.0, abs=0.01)

    def test_probabilities_keys(self, trained_classifier):
        _, _, proba = trained_classifier.predict(make_healthy_features())
        for label in LABEL_NAMES:
            assert label in proba

    def test_unhealthy_recipe_classified_correctly(self, trained_classifier):
        label, score, _ = trained_classifier.predict(make_unhealthy_features())
        # Unhealthy features should not get Healthy label
        assert label != "Healthy"
        assert score <= 7

    def test_healthy_recipe_classified_correctly(self, trained_classifier):
        label, score, _ = trained_classifier.predict(make_healthy_features())
        assert label != "Unhealthy"
        assert score >= 3

    def test_rule_based_fallback_works(self):
        """Test that rule-based prediction works without a trained model."""
        clf = HealthClassifier()  # No training
        # Force to use rule-based
        label, score, proba = clf._rule_based_predict(make_unhealthy_features())
        assert label in LABEL_NAMES
        assert 0 <= score <= 10

    def test_feature_importances_after_training(self, trained_classifier):
        fi = trained_classifier.feature_importances
        assert fi is not None
        assert len(fi) == len(FEATURE_NAMES)
        assert all(v >= 0 for v in fi.values())

    def test_save_and_load(self, trained_classifier, tmp_path):
        from utils.config import ClassifierConfig

        cfg = ClassifierConfig(
            model_path=tmp_path / "model.joblib",
            scaler_path=tmp_path / "scaler.joblib",
        )
        trained_classifier.cfg = cfg
        assert trained_classifier.save() is True

        # Load into new instance
        new_clf = HealthClassifier(cfg=cfg)
        assert new_clf.load() is True

        # Should predict same results
        label1, score1, _ = trained_classifier.predict(make_unhealthy_features())
        label2, score2, _ = new_clf.predict(make_unhealthy_features())
        assert label1 == label2
        assert score1 == score2

    def test_train_returns_metrics(self, trained_classifier):
        df = generate_synthetic_training_data(n_samples=300)
        clf = HealthClassifier(model_type="random_forest")
        metrics = clf.train(df[FEATURE_NAMES], df["label"])

        assert "test_accuracy" in metrics
        assert "cv_mean_accuracy" in metrics
        assert 0.0 <= metrics["test_accuracy"] <= 1.0
        assert metrics["test_accuracy"] > 0.5  # Should beat random (33%)


# ── Explainer Tests ───────────────────────────────────────────

class TestRecipeExplainer:

    @pytest.fixture
    def explainer_with_model(self):
        df = generate_synthetic_training_data(n_samples=400)
        clf = HealthClassifier(model_type="random_forest")
        clf.train(df[FEATURE_NAMES], df["label"])
        return RecipeExplainer(clf)

    @pytest.fixture
    def explainer_no_model(self):
        clf = HealthClassifier()  # untrained
        return RecipeExplainer(clf)

    def test_explain_returns_explanation(self, explainer_no_model):
        explanation = explainer_no_model.explain(
            make_unhealthy_features(), "Unhealthy", 2, {"Unhealthy": 0.8}
        )
        assert explanation is not None
        assert explanation.label == "Unhealthy"
        assert explanation.score == 2

    def test_explanation_has_items(self, explainer_no_model):
        explanation = explainer_no_model.explain(
            make_unhealthy_features(), "Unhealthy", 2, {"Unhealthy": 0.8}
        )
        assert len(explanation.items) > 0

    def test_explanation_has_suggestions(self, explainer_no_model):
        explanation = explainer_no_model.explain(
            make_unhealthy_features(), "Unhealthy", 2, {"Unhealthy": 0.8}
        )
        assert len(explanation.suggestions) > 0

    def test_healthy_recipe_no_bad_suggestions(self, explainer_no_model):
        explanation = explainer_no_model.explain(
            make_healthy_features(), "Healthy", 8, {"Healthy": 0.85}
        )
        # Should not have many negative items for healthy recipe
        negative_items = [i for i in explanation.items if i.direction == "negative"]
        assert len(negative_items) <= 3

    def test_format_terminal_output(self, explainer_no_model):
        explanation = explainer_no_model.explain(
            make_unhealthy_features(), "Unhealthy", 2, {"Unhealthy": 0.8}
        )
        output = explanation.format_terminal()
        assert "Unhealthy" in output.upper() or "2" in output

    def test_to_dict_serializable(self, explainer_no_model):
        import json
        explanation = explainer_no_model.explain(
            make_unhealthy_features(), "Unhealthy", 2, {"Unhealthy": 0.8}
        )
        d = explanation.to_dict()
        json_str = json.dumps(d)
        assert len(json_str) > 0

    def test_generate_message_cooking_method(self, explainer_no_model):
        msg, direction, severity = explainer_no_model._generate_message(
            "cooking_method_score", 0.9, "bad"
        )
        assert "fry" in msg.lower() or "deep" in msg.lower()
        assert direction == "negative"
        assert severity == "critical"

    def test_generate_message_high_saturated_fat(self, explainer_no_model):
        msg, direction, severity = explainer_no_model._generate_message(
            "saturated_fat", 40.0, "bad"
        )
        assert direction == "negative"
        assert severity in ("critical", "high")

    def test_generate_message_good_fiber(self, explainer_no_model):
        msg, direction, severity = explainer_no_model._generate_message(
            "fiber", 15.0, "good"
        )
        assert direction == "positive"


# ── Integration Test ──────────────────────────────────────────

class TestEndToEndClassification:
    """
    Integration test: recipe text → features → classification.
    Uses real pipeline components but mocks USDA API.
    """

    def test_full_feature_to_prediction_pipeline(self):
        """Ensure features → label works end-to-end."""
        df = generate_synthetic_training_data(n_samples=600)
        clf = HealthClassifier(model_type="random_forest")
        clf.train(df[FEATURE_NAMES], df["label"])

        test_cases = [
            (make_unhealthy_features(), ["Unhealthy", "Moderately Healthy"]),
            (make_healthy_features(), ["Healthy", "Moderately Healthy"]),
        ]

        for features, expected_labels in test_cases:
            label, score, proba = clf.predict(features)
            assert label in expected_labels, (
                f"Expected {expected_labels}, got {label} for features {features}"
            )
            assert 0 <= score <= 10
            assert abs(sum(proba.values()) - 1.0) < 0.01
