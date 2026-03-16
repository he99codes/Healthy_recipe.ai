"""
app.py
────────────────────────────────────────────────────────────────
Main Entry Point & Pipeline Orchestrator

Wires together all pipeline stages:
  Speech → NLP → Nutrition → Classification → Explanation

Usage:
    python app.py                                      # Gradio UI
    python app.py --interface cli                      # CLI mode
    python app.py --input text --text "2 cups butter, fried chicken"
    python app.py --input audio --file recipe.wav
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import print as rprint

sys.path.insert(0, str(Path(__file__).parent))

from speech_module.transcriber import SpeechTranscriber
from recipe_nlp.extractor import RecipeExtractor, RecipeStructure
from nutrition_engine.mapper import NutritionMapper, NutritionAggregator, RecipeNutrition
from health_classifier.model import HealthClassifier, LABEL_EMOJI
from health_classifier.explainer import RecipeExplainer, Explanation
from health_classifier.feature_engineering import FeatureEngineer
from utils.config import config
from utils.logger import logger

console = Console()


# ── Pipeline Result ───────────────────────────────────────────

@dataclass
class PipelineResult:
    """Complete output of the recipe health analysis pipeline."""
    input_text: str = ""
    transcription_confidence: float = 1.0

    recipe_structure: Optional[RecipeStructure] = None
    nutrition: Optional[RecipeNutrition] = None
    features: Optional[Dict[str, float]] = None

    label: str = ""
    health_score: int = 0
    probabilities: Dict[str, float] = field(default_factory=dict)
    explanation: Optional[Explanation] = None

    processing_time_sec: float = 0.0
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.error is None and bool(self.label)

    def summary_dict(self) -> dict:
        """Return a JSON-serializable summary."""
        result = {
            "input_text": self.input_text[:200],
            "label": self.label,
            "health_score": self.health_score,
            "probabilities": self.probabilities,
            "processing_time_sec": round(self.processing_time_sec, 2),
        }
        if self.nutrition:
            result["nutrition_per_serving"] = self.nutrition.per_serving
        if self.explanation:
            result["explanation"] = self.explanation.to_dict()
        return result


# ── Pipeline Orchestrator ─────────────────────────────────────

class RecipeHealthPipeline:
    """
    End-to-end recipe health analysis pipeline.

    Orchestrates all stages:
      1. Speech recognition (optional)
      2. NLP ingredient extraction
      3. Nutrition mapping & aggregation
      4. Health classification
      5. SHAP explainability

    Usage:
        pipeline = RecipeHealthPipeline()
        result = pipeline.analyze_text("2 cups butter, fried chicken, heavy cream")
        result = pipeline.analyze_audio("recipe.wav")
    """

    def __init__(self):
        logger.info("Initializing Recipe Health Pipeline...")
        self._transcriber = None
        self._extractor = RecipeExtractor()
        self._mapper = NutritionMapper()
        self._aggregator = NutritionAggregator()
        self._classifier = HealthClassifier()
        self._explainer = RecipeExplainer(self._classifier)
        self._feature_engineer = FeatureEngineer()
        logger.info("Pipeline ready.")

    @property
    def transcriber(self) -> SpeechTranscriber:
        """Lazy-load speech transcriber (heavy model)."""
        if self._transcriber is None:
            self._transcriber = SpeechTranscriber()
        return self._transcriber

    # ── Public API ────────────────────────────────────────────

    def analyze_text(self, recipe_text: str) -> PipelineResult:
        """
        Analyze a recipe from text input.

        Args:
            recipe_text: Raw recipe text string.

        Returns:
            PipelineResult with all analysis stages completed.
        """
        result = PipelineResult(input_text=recipe_text, transcription_confidence=1.0)
        return self._run_pipeline(result)

    def analyze_audio(self, audio_path: str) -> PipelineResult:
        """
        Analyze a recipe from audio input.

        Args:
            audio_path: Path to .wav/.mp3/.m4a audio file.

        Returns:
            PipelineResult with transcription + analysis.
        """
        result = PipelineResult()
        try:
            text, confidence = self.transcriber.transcribe(audio_path)
            result.input_text = text
            result.transcription_confidence = confidence
        except Exception as e:
            result.error = f"Speech recognition failed: {e}"
            return result

        return self._run_pipeline(result)

    # ── Internal Pipeline ─────────────────────────────────────

    def _run_pipeline(self, result: PipelineResult) -> PipelineResult:
        """Run stages 2–5 on a result with input_text populated."""
        t_start = time.time()

        try:
            # Stage 2: NLP Extraction
            logger.info("[Stage 2] NLP extraction...")
            result.recipe_structure = self._extractor.extract(result.input_text)

            if not result.recipe_structure.ingredients:
                result.error = (
                    "No ingredients could be identified in the recipe text. "
                    "Please provide a more detailed recipe."
                )
                return result

            # Stage 3: Nutrition Mapping
            logger.info("[Stage 3] Nutrition mapping...")
            ing_nutritions = self._mapper.map_ingredients(
                result.recipe_structure.ingredients
            )
            result.nutrition = self._aggregator.aggregate(
                ing_nutritions,
                servings=result.recipe_structure.servings_hint,
                cooking_methods=result.recipe_structure.cooking_methods,
            )

            # Stage 4: Feature Engineering + Classification
            logger.info("[Stage 4] Health classification...")
            result.features = self._feature_engineer.extract(result.nutrition)
            result.label, result.health_score, result.probabilities = (
                self._classifier.predict(result.features)
            )

            # Stage 5: Explainability
            logger.info("[Stage 5] Generating explanation...")
            result.explanation = self._explainer.explain(
                result.features,
                result.label,
                result.health_score,
                result.probabilities,
            )

        except Exception as e:
            logger.error(f"Pipeline error: {e}", exc_info=True)
            result.error = f"Pipeline error: {e}"

        result.processing_time_sec = time.time() - t_start
        logger.info(
            f"Pipeline completed in {result.processing_time_sec:.2f}s: "
            f"{result.label} (score={result.health_score}/10)"
        )
        return result


# ── Terminal Display ──────────────────────────────────────────

def display_result_terminal(result: PipelineResult):
    """Pretty-print pipeline result to terminal using Rich."""

    if not result.success:
        console.print(f"[bold red]Error:[/bold red] {result.error}")
        return

    # Header
    emoji = LABEL_EMOJI.get(result.label, "⚪")
    label_colors = {
        "Healthy": "bold green",
        "Moderately Healthy": "bold yellow",
        "Unhealthy": "bold red",
    }
    label_style = label_colors.get(result.label, "bold white")

    console.print()
    console.print(Panel.fit(
        f"[{label_style}]{emoji}  {result.label.upper()}  |  Score: {result.health_score}/10[/{label_style}]",
        border_style="green" if result.label == "Healthy" else
                     "yellow" if "Moderate" in result.label else "red",
        title="[bold]Recipe Health Analysis[/bold]",
    ))

    # Transcribed text (if from audio)
    if result.transcription_confidence < 1.0:
        console.print(
            f"\n[bold]📢 Transcribed Recipe[/bold] "
            f"[dim](confidence: {result.transcription_confidence:.0%})[/dim]"
        )
        console.print(f"  [italic]{result.input_text[:200]}[/italic]")

    # Ingredients table
    if result.recipe_structure and result.recipe_structure.ingredients:
        console.print("\n[bold]🧪 Identified Ingredients[/bold]")
        ing_table = Table(show_header=True, header_style="dim")
        ing_table.add_column("Ingredient", style="cyan")
        ing_table.add_column("Quantity")
        ing_table.add_column("Method")
        ing_table.add_column("Flag", justify="center")

        for ing in result.recipe_structure.ingredients:
            flag = "⚠ High-risk" if ing.is_high_risk else ("✓ Healthy" if ing.is_healthy else "")
            flag_style = "red" if ing.is_high_risk else "green" if ing.is_healthy else ""
            ing_table.add_row(
                ing.name,
                ing.quantity or "—",
                ing.method or "—",
                f"[{flag_style}]{flag}[/{flag_style}]" if flag else "—",
            )
        console.print(ing_table)

    # Nutrition table
    if result.nutrition:
        console.print("\n[bold]📊 Nutrition per Serving[/bold]")
        nutr_table = Table(show_header=True, header_style="dim")
        nutr_table.add_column("Nutrient", style="cyan")
        nutr_table.add_column("Amount", justify="right")
        nutr_table.add_column("% Daily Value", justify="right")
        nutr_table.add_column("Level", justify="center")

        daily = config.classifier.daily_recommended
        ps = result.nutrition.per_serving
        units = {
            "calories": "kcal", "total_fat": "g", "saturated_fat": "g",
            "protein": "g", "carbohydrates": "g", "sugar": "g",
            "fiber": "g", "sodium": "mg",
        }

        for key, unit in units.items():
            val = ps.get(key, 0)
            ref = daily.get(key, 1)
            pct = (val / ref * 100) if ref else 0

            if key in ("fiber", "protein"):  # Higher is better
                if pct >= 30: level, style = "HIGH ✓", "green"
                elif pct >= 15: level, style = "MODERATE", "yellow"
                else: level, style = "LOW ✗", "red"
            else:  # Lower is better
                if pct > 75: level, style = "VERY HIGH ✗", "red"
                elif pct > 40: level, style = "HIGH", "yellow"
                else: level, style = "OK ✓", "green"

            nutr_table.add_row(
                key.replace("_", " ").title(),
                f"{val:.1f} {unit}",
                f"{pct:.0f}%",
                f"[{style}]{level}[/{style}]",
            )
        console.print(nutr_table)

    # Explanation
    if result.explanation:
        console.print("\n[bold]🔍 Key Factors (SHAP Analysis)[/bold]")
        for item in result.explanation.items[:5]:
            icon = "✗" if item.direction == "negative" else "✓"
            style = "red" if item.direction == "negative" else "green"
            console.print(f"  [{style}]{icon}[/{style}] {item.message}")

        if result.explanation.cooking_method_note:
            console.print(
                f"  [yellow]⚠[/yellow]  {result.explanation.cooking_method_note}"
            )

        if result.explanation.suggestions:
            console.print("\n[bold]💡 Suggestions[/bold]")
            for s in result.explanation.suggestions:
                console.print(f"  [dim]→[/dim] {s}")

    # Footer
    console.print(
        f"\n[dim]Processed in {result.processing_time_sec:.2f}s[/dim]\n"
    )


# ── CLI Interface ─────────────────────────────────────────────

def run_cli():
    """Interactive CLI interface for the pipeline."""
    console.print(Panel.fit(
        "[bold green]🥗 Recipe Health Analyzer[/bold green]\n"
        "[dim]AI-powered nutritional analysis for spoken and written recipes[/dim]",
        border_style="green",
    ))

    pipeline = RecipeHealthPipeline()

    while True:
        console.print("\n[bold]Choose input mode:[/bold]")
        console.print("  [cyan]1[/cyan] — Enter recipe text")
        console.print("  [cyan]2[/cyan] — Analyze audio file")
        console.print("  [cyan]q[/cyan] — Quit")

        choice = console.input("\n[bold cyan]>[/bold cyan] ").strip().lower()

        if choice == "q":
            console.print("[dim]Goodbye![/dim]")
            break

        elif choice == "1":
            text = console.input(
                "\n[bold]Enter recipe text[/bold] (ingredients, quantities, methods):\n> "
            ).strip()
            if not text:
                continue

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                progress.add_task("Analyzing recipe...", total=None)
                result = pipeline.analyze_text(text)

            display_result_terminal(result)

        elif choice == "2":
            audio_path = console.input(
                "\n[bold]Enter audio file path:[/bold]\n> "
            ).strip()
            if not Path(audio_path).exists():
                console.print(f"[red]File not found: {audio_path}[/red]")
                continue

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                progress.add_task("Transcribing and analyzing...", total=None)
                result = pipeline.analyze_audio(audio_path)

            display_result_terminal(result)

        else:
            console.print("[yellow]Invalid choice.[/yellow]")


# ── Argument-based CLI ────────────────────────────────────────

def run_from_args(args):
    """Run pipeline from command-line arguments."""
    pipeline = RecipeHealthPipeline()

    if args.input == "text":
        if not args.text:
            console.print("[red]--text required when --input text[/red]")
            sys.exit(1)
        result = pipeline.analyze_text(args.text)

    elif args.input == "audio":
        if not args.file:
            console.print("[red]--file required when --input audio[/red]")
            sys.exit(1)
        result = pipeline.analyze_audio(args.file)

    else:
        console.print(f"[red]Unknown input type: {args.input}[/red]")
        sys.exit(1)

    if args.json:
        import json
        print(json.dumps(result.summary_dict(), indent=2))
    else:
        display_result_terminal(result)


# ── Main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="🥗 Recipe Health Analyzer — AI-powered nutritional analysis"
    )
    parser.add_argument(
        "--interface",
        choices=["gradio", "cli"],
        default="gradio",
        help="UI mode: 'gradio' (web) or 'cli' (terminal). Default: gradio",
    )
    parser.add_argument(
        "--input",
        choices=["text", "audio"],
        default=None,
        help="Input type for non-interactive mode",
    )
    parser.add_argument("--text", type=str, help="Recipe text (used with --input text)")
    parser.add_argument("--file", type=str, help="Audio file path (used with --input audio)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")

    args = parser.parse_args()

    # Non-interactive single-shot mode
    if args.input:
        run_from_args(args)
        return

    # Interactive modes - default to Gradio (required for Hugging Face Spaces)
    if args.interface == "cli":
        run_cli()
    else:
        # Gradio web UI (default, required for HF Spaces)
        from interface.gradio_app import launch_gradio
        launch_gradio()


if __name__ == "__main__":
    main()
