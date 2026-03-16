"""
train.py
────────────────────────────────────────────────────────────────
Model Training Script

Trains the recipe health classifier using:
1. Synthetic nutritional data (or real labeled dataset if available)
2. Multi-model comparison (XGBoost, LightGBM, RandomForest)
3. Saves the best model to disk

Usage:
    python train.py
    python train.py --model xgboost
    python train.py --model lightgbm --samples 5000
    python train.py --data datasets/my_recipes.csv
"""

import argparse
import sys
import json
from pathlib import Path

import pandas as pd
import numpy as np
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import print as rprint

# Ensure project root on path
sys.path.insert(0, str(Path(__file__).parent))

from health_classifier.model import HealthClassifier, FEATURE_NAMES, LABEL_TO_INT
from health_classifier.feature_engineering import generate_synthetic_training_data
from utils.config import config
from utils.logger import logger

console = Console()


def load_or_generate_data(
    data_path: str = None, n_samples: int = 2000
) -> pd.DataFrame:
    """Load training data from CSV or generate synthetic data."""

    if data_path and Path(data_path).exists():
        console.print(f"[cyan]Loading training data from: {data_path}[/cyan]")
        df = pd.read_csv(data_path)
        console.print(f"Loaded {len(df)} samples.")

        # Validate required columns
        missing = set(FEATURE_NAMES) - set(df.columns)
        if missing:
            raise ValueError(f"CSV missing required columns: {missing}")
        if "label" not in df.columns:
            raise ValueError("CSV must have a 'label' column")

        return df

    console.print(
        f"[yellow]No data file provided. Generating {n_samples} synthetic samples...[/yellow]"
    )
    df = generate_synthetic_training_data(n_samples)

    # Save for reproducibility
    out_path = config.nutrition.cache_file.parent / "training_data.csv"
    df.to_csv(out_path, index=False)
    console.print(f"[green]Saved synthetic training data to: {out_path}[/green]")
    return df


def train_single_model(
    model_type: str, df: pd.DataFrame
) -> tuple[HealthClassifier, dict]:
    """Train a single model type and return trained classifier + metrics."""
    X = df[FEATURE_NAMES]
    y = df["label"]

    clf = HealthClassifier(model_type=model_type)
    metrics = clf.train(X, y)

    return clf, metrics


def train_all_models(df: pd.DataFrame) -> dict:
    """Compare all model types and return their metrics."""
    model_types = ["xgboost", "lightgbm", "random_forest"]
    results = {}

    for mtype in model_types:
        console.print(f"\n[bold cyan]Training {mtype}...[/bold cyan]")
        try:
            clf, metrics = train_single_model(mtype, df)
            results[mtype] = {"classifier": clf, "metrics": metrics}
            console.print(
                f"  ✓ Accuracy: {metrics['test_accuracy']:.3f} | "
                f"CV: {metrics['cv_mean_accuracy']:.3f} ± {metrics['cv_std']:.3f}"
            )
        except ImportError as e:
            console.print(f"  [yellow]Skipping {mtype}: {e}[/yellow]")
        except Exception as e:
            console.print(f"  [red]Failed {mtype}: {e}[/red]")

    return results


def display_comparison_table(results: dict):
    """Display model comparison table using Rich."""
    table = Table(title="Model Comparison", show_header=True, header_style="bold magenta")
    table.add_column("Model", style="cyan", no_wrap=True)
    table.add_column("Test Accuracy", justify="right")
    table.add_column("CV Accuracy", justify="right")
    table.add_column("CV Std", justify="right")
    table.add_column("Status", justify="center")

    best_acc = max(
        r["metrics"]["test_accuracy"] for r in results.values()
    ) if results else 0

    for mtype, result in results.items():
        m = result["metrics"]
        acc = m["test_accuracy"]
        is_best = "⭐ Best" if acc == best_acc else ""
        table.add_row(
            mtype,
            f"{acc:.3f}",
            f"{m['cv_mean_accuracy']:.3f}",
            f"{m['cv_std']:.3f}",
            is_best,
        )

    console.print(table)


def main():
    parser = argparse.ArgumentParser(
        description="Train the Recipe Health Classifier"
    )
    parser.add_argument(
        "--model",
        choices=["xgboost", "lightgbm", "random_forest", "all"],
        default="xgboost",
        help="Model type to train (default: xgboost)",
    )
    parser.add_argument(
        "--data",
        type=str,
        default=None,
        help="Path to CSV training data (optional; will generate synthetic if not provided)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=2000,
        help="Number of synthetic samples to generate (default: 2000)",
    )
    args = parser.parse_args()

    console.print(
        Panel.fit(
            "[bold green]🥗 Recipe Health Classifier — Training[/bold green]\n"
            f"Model: [cyan]{args.model}[/cyan]  |  Samples: [cyan]{args.samples}[/cyan]",
            border_style="green",
        )
    )

    # Load data
    df = load_or_generate_data(args.data, args.samples)

    label_dist = df["label"].value_counts().to_dict()
    console.print(f"\n[bold]Label distribution:[/bold] {label_dist}")

    if args.model == "all":
        # Train all models and compare
        results = train_all_models(df)

        if not results:
            console.print("[red]No models could be trained![/red]")
            sys.exit(1)

        console.print("\n")
        display_comparison_table(results)

        # Save the best model
        best_type = max(
            results, key=lambda k: results[k]["metrics"]["test_accuracy"]
        )
        best_clf = results[best_type]["classifier"]
        best_clf.save()
        console.print(
            f"\n[bold green]✓ Best model ({best_type}) saved to disk.[/bold green]"
        )

    else:
        # Train single model
        clf, metrics = train_single_model(args.model, df)

        console.print(
            Panel(
                f"[bold green]Training Complete[/bold green]\n"
                f"Model: [cyan]{args.model}[/cyan]\n"
                f"Test Accuracy: [bold]{metrics['test_accuracy']:.3f}[/bold]\n"
                f"CV Accuracy: [bold]{metrics['cv_mean_accuracy']:.3f} ± {metrics['cv_std']:.3f}[/bold]",
                border_style="green",
            )
        )

        # Show feature importances
        fi = clf.feature_importances
        if fi:
            sorted_fi = sorted(fi.items(), key=lambda x: x[1], reverse=True)
            console.print("\n[bold]Feature Importances:[/bold]")
            for feat, imp in sorted_fi[:8]:
                bar = "█" * int(imp * 40)
                console.print(f"  {feat:30s} {bar} {imp:.4f}")

        clf.save()
        console.print(
            f"\n[bold green]✓ Model saved to: {config.classifier.model_path}[/bold green]"
        )

    # Save training report
    report_path = Path("models") / "training_report.json"
    report_path.parent.mkdir(exist_ok=True)
    if args.model != "all":
        with open(report_path, "w") as f:
            # Remove non-serializable items
            serializable = {k: v for k, v in metrics.items() if k != "classification_report"}
            json.dump(serializable, f, indent=2)
        console.print(f"[dim]Report saved: {report_path}[/dim]")


if __name__ == "__main__":
    main()
