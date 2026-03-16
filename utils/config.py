"""
utils/config.py
────────────────────────────────────────────────────────────────
Centralized configuration for the Recipe Health Analyzer.
All tunable parameters, paths, and API settings live here.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional
from dotenv import load_dotenv

load_dotenv()

# ── Project Root ─────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
DATASETS_DIR = ROOT_DIR / "datasets"
MODELS_DIR = ROOT_DIR / "models"
MODELS_DIR.mkdir(exist_ok=True)
DATASETS_DIR.mkdir(exist_ok=True)


# ── Speech Module Config ─────────────────────────────────────
@dataclass
class SpeechConfig:
    # "whisper" or "wav2vec2"
    backend: str = "whisper"

    # Whisper settings
    whisper_model_size: str = "base"        # tiny, base, small, medium, large
    whisper_language: str = "en"
    whisper_device: str = "cpu"             # "cpu" or "cuda"

    # Wav2Vec2 settings
    wav2vec2_model: str = "facebook/wav2vec2-base-960h"

    # Audio preprocessing
    sample_rate: int = 16000
    max_audio_duration_sec: int = 300       # 5 minutes max


# ── NLP Config ───────────────────────────────────────────────
@dataclass
class NLPConfig:
    spacy_model: str = "en_core_web_sm"

    # HuggingFace NER model (fallback / enhancement)
    ner_model: str = "dslim/bert-base-NER"
    use_transformer_ner: bool = False       # Set True for higher accuracy

    # Cooking method keywords
    cooking_methods: List[str] = field(default_factory=lambda: [
        "fried", "deep-fried", "pan-fried", "stir-fried",
        "baked", "roasted", "grilled", "broiled",
        "boiled", "steamed", "poached", "simmered",
        "sautéed", "sauteed", "braised", "slow-cooked",
        "raw", "fresh", "smoked", "cured",
    ])

    # Health penalty for cooking methods (0=best, 1=worst)
    cooking_method_scores: dict = field(default_factory=lambda: {
        "raw": 0.0, "steamed": 0.1, "poached": 0.1,
        "boiled": 0.2, "grilled": 0.2, "broiled": 0.25,
        "baked": 0.3, "roasted": 0.35, "sauteed": 0.45,
        "sautéed": 0.45, "simmered": 0.4, "braised": 0.4,
        "slow-cooked": 0.35, "smoked": 0.5, "cured": 0.6,
        "stir-fried": 0.55, "pan-fried": 0.65,
        "fried": 0.85, "deep-fried": 1.0,
    })


# ── Nutrition Config ─────────────────────────────────────────
@dataclass
class NutritionConfig:
    usda_api_key: str = field(
        default_factory=lambda: os.getenv("USDA_API_KEY", "DEMO_KEY")
    )
    usda_base_url: str = "https://api.nal.usda.gov/fdc/v1"

    cache_file: Path = DATASETS_DIR / "nutrition_cache.json"
    use_cache: bool = True

    # Default serving size in grams when not specified
    default_serving_g: float = 100.0

    # Nutritional keys to extract (matching USDA nutrient names)
    target_nutrients: List[str] = field(default_factory=lambda: [
        "Energy",           # kcal
        "Total lipid (fat)",
        "Fatty acids, total saturated",
        "Protein",
        "Carbohydrate, by difference",
        "Sugars, total including NLEA",
        "Fiber, total dietary",
        "Sodium, Na",
    ])

    # Internal short names
    nutrient_keys: List[str] = field(default_factory=lambda: [
        "calories", "total_fat", "saturated_fat",
        "protein", "carbohydrates", "sugar", "fiber", "sodium"
    ])


# ── Classifier Config ─────────────────────────────────────────
@dataclass
class ClassifierConfig:
    # "xgboost", "lightgbm", or "random_forest"
    model_type: str = "xgboost"

    model_path: Path = MODELS_DIR / "health_classifier.joblib"
    scaler_path: Path = MODELS_DIR / "feature_scaler.joblib"

    # Health label thresholds (score 0-10)
    label_thresholds: dict = field(default_factory=lambda: {
        "Healthy": (7, 10),
        "Moderately Healthy": (4, 7),
        "Unhealthy": (0, 4),
    })

    # XGBoost hyperparameters
    xgb_params: dict = field(default_factory=lambda: {
        "n_estimators": 200,
        "max_depth": 6,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "use_label_encoder": False,
        "eval_metric": "mlogloss",
        "random_state": 42,
    })

    # LightGBM hyperparameters
    lgbm_params: dict = field(default_factory=lambda: {
        "n_estimators": 200,
        "max_depth": 6,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "random_state": 42,
        "verbose": -1,
    })

    # RandomForest hyperparameters
    rf_params: dict = field(default_factory=lambda: {
        "n_estimators": 200,
        "max_depth": 8,
        "min_samples_split": 5,
        "random_state": 42,
        "n_jobs": -1,
    })

    # Daily recommended values (FDA guidelines)
    daily_recommended: dict = field(default_factory=lambda: {
        "calories": 2000,
        "total_fat": 78,
        "saturated_fat": 20,
        "protein": 50,
        "carbohydrates": 275,
        "sugar": 50,
        "fiber": 28,
        "sodium": 2300,
    })


# ── Master Config ─────────────────────────────────────────────
@dataclass
class AppConfig:
    speech: SpeechConfig = field(default_factory=SpeechConfig)
    nlp: NLPConfig = field(default_factory=NLPConfig)
    nutrition: NutritionConfig = field(default_factory=NutritionConfig)
    classifier: ClassifierConfig = field(default_factory=ClassifierConfig)

    # Number of servings assumed per recipe
    default_servings: int = 4

    debug: bool = False
    log_level: str = "INFO"


# Singleton config instance
config = AppConfig()
