"""
interface/gradio_app.py
────────────────────────────────────────────────────────────────
Gradio Web Interface

Provides a user-friendly web UI with:
  - Text input tab: paste/type recipe text
  - Audio input tab: upload audio file
  - Results panel: health score, nutrition chart, explanation
  - Ingredient breakdown table
"""

from __future__ import annotations

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import gradio as gr
import pandas as pd

from app import RecipeHealthPipeline, PipelineResult
from health_classifier.model import LABEL_EMOJI
from utils.config import config
from utils.logger import logger

# ── Singleton pipeline ────────────────────────────────────────
_pipeline: RecipeHealthPipeline = None


def get_pipeline() -> RecipeHealthPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = RecipeHealthPipeline()
    return _pipeline


# ── Result Formatters ─────────────────────────────────────────

def format_score_html(label: str, score: int, probabilities: dict) -> str:
    """Format health score as styled HTML."""
    colors = {
        "Healthy": ("#22c55e", "#dcfce7"),
        "Moderately Healthy": ("#f59e0b", "#fef3c7"),
        "Unhealthy": ("#ef4444", "#fee2e2"),
    }
    color, bg = colors.get(label, ("#6b7280", "#f3f4f6"))
    emoji = LABEL_EMOJI.get(label, "⚪")

    # Score bar
    bar_pct = score * 10
    bar_color = color

    prob_html = "".join([
        f'<div style="display:flex;justify-content:space-between;margin:2px 0;">'
        f'<span>{lbl}</span>'
        f'<span style="font-weight:bold;">{prob:.1%}</span>'
        f'</div>'
        for lbl, prob in sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
    ])

    return f"""
    <div style="font-family:system-ui;padding:20px;border-radius:12px;background:{bg};border:2px solid {color};">
        <div style="font-size:2.5rem;text-align:center;margin-bottom:8px;">{emoji}</div>
        <div style="font-size:1.8rem;font-weight:bold;color:{color};text-align:center;">{label}</div>
        <div style="text-align:center;color:#6b7280;margin:4px 0;">Health Score</div>
        <div style="text-align:center;font-size:3rem;font-weight:bold;color:{color};">{score}<span style="font-size:1.5rem;color:#9ca3af;">/10</span></div>

        <div style="margin:16px 0;">
            <div style="background:#e5e7eb;border-radius:8px;height:16px;overflow:hidden;">
                <div style="background:{bar_color};width:{bar_pct}%;height:100%;border-radius:8px;transition:width 0.5s;"></div>
            </div>
        </div>

        <div style="background:rgba(255,255,255,0.5);border-radius:8px;padding:12px;margin-top:12px;">
            <div style="font-weight:600;margin-bottom:6px;color:#374151;">Class Probabilities</div>
            {prob_html}
        </div>
    </div>
    """


def format_nutrition_table(nutrition_per_serving: dict) -> pd.DataFrame:
    """Format nutrition dict as a displayable DataFrame."""
    daily = config.classifier.daily_recommended
    units = {
        "calories": "kcal", "total_fat": "g", "saturated_fat": "g",
        "protein": "g", "carbohydrates": "g", "sugar": "g",
        "fiber": "g", "sodium": "mg",
    }
    labels = {
        "calories": "🔥 Calories", "total_fat": "🥑 Total Fat",
        "saturated_fat": "⚠ Saturated Fat", "protein": "💪 Protein",
        "carbohydrates": "🍞 Carbohydrates", "sugar": "🍬 Sugar",
        "fiber": "🌾 Fiber", "sodium": "🧂 Sodium",
    }

    rows = []
    for key, unit in units.items():
        val = nutrition_per_serving.get(key, 0)
        ref = daily.get(key, 1) or 1
        pct = (val / ref) * 100

        # Status emoji
        if key in ("fiber", "protein"):
            status = "🟢 Good" if pct >= 20 else "🟡 Low" if pct >= 10 else "🔴 Very Low"
        else:
            status = "🔴 Very High" if pct > 75 else "🟡 High" if pct > 40 else "🟢 OK"

        rows.append({
            "Nutrient": labels.get(key, key),
            "Amount": f"{val:.1f} {unit}",
            "% Daily Value": f"{pct:.0f}%",
            "Status": status,
        })

    return pd.DataFrame(rows)


def format_ingredients_table(ingredients: list) -> pd.DataFrame:
    """Format ingredient list as DataFrame."""
    rows = []
    for ing in ingredients:
        rows.append({
            "Ingredient": ing.get("name", ""),
            "Quantity": ing.get("quantity") or "—",
            "Cooking Method": ing.get("method") or "—",
        })
    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["Ingredient", "Quantity", "Cooking Method"])


def format_explanation_html(explanation_dict: dict) -> str:
    """Format SHAP explanation as styled HTML."""
    if not explanation_dict:
        return ""

    factors = explanation_dict.get("factors", [])
    suggestions = explanation_dict.get("suggestions", [])

    factor_html = ""
    for f in factors[:5]:
        direction = f.get("direction", "neutral")
        msg = f.get("message", "")
        if direction == "negative":
            icon, color = "✗", "#ef4444"
        elif direction == "positive":
            icon, color = "✓", "#22c55e"
        else:
            icon, color = "•", "#6b7280"

        factor_html += f"""
        <div style="display:flex;align-items:flex-start;margin:6px 0;padding:8px;
                    background:#f9fafb;border-radius:6px;">
            <span style="color:{color};font-weight:bold;margin-right:10px;font-size:1.1rem;">{icon}</span>
            <span style="color:#374151;">{msg}</span>
        </div>
        """

    suggestion_html = ""
    for s in suggestions[:4]:
        suggestion_html += f"""
        <div style="display:flex;align-items:flex-start;margin:4px 0;">
            <span style="color:#3b82f6;margin-right:8px;">→</span>
            <span style="color:#374151;">{s}</span>
        </div>
        """

    return f"""
    <div style="font-family:system-ui;">
        <div style="font-weight:700;font-size:1.1rem;margin-bottom:10px;color:#111827;">
            🔍 Key Health Factors
        </div>
        {factor_html}

        {'<div style="font-weight:700;font-size:1.1rem;margin:16px 0 10px;color:#111827;">💡 Recommendations</div>' if suggestions else ''}
        {suggestion_html}
    </div>
    """


# ── Gradio Handler Functions ──────────────────────────────────

def analyze_text_recipe(recipe_text: str):
    """Gradio handler for text input."""
    if not recipe_text or not recipe_text.strip():
        return (
            "<div style='color:#ef4444;padding:20px;'>Please enter a recipe.</div>",
            pd.DataFrame(),
            pd.DataFrame(),
            "<div>No analysis yet.</div>",
            ""
        )

    pipeline = get_pipeline()
    result = pipeline.analyze_text(recipe_text)

    return _format_outputs(result)


def analyze_audio_recipe(audio_path: str):
    """Gradio handler for audio input."""
    if not audio_path:
        return (
            "<div style='color:#ef4444;padding:20px;'>Please upload an audio file.</div>",
            pd.DataFrame(),
            pd.DataFrame(),
            "<div>No analysis yet.</div>",
            ""
        )

    pipeline = get_pipeline()
    result = pipeline.analyze_audio(audio_path)

    return _format_outputs(result, show_transcript=True)


def _format_outputs(result: PipelineResult, show_transcript: bool = False):
    """Convert PipelineResult to Gradio output values."""
    if not result.success:
        error_html = f"""
        <div style="padding:20px;background:#fee2e2;border-radius:8px;color:#dc2626;">
            <strong>Error:</strong> {result.error}
        </div>
        """
        return (
            error_html,
            pd.DataFrame(),
            pd.DataFrame(),
            "<div>Analysis failed.</div>",
            "",
        )

    score_html = format_score_html(result.label, result.health_score, result.probabilities)

    nutrition_df = format_nutrition_table(result.nutrition.per_serving) if result.nutrition else pd.DataFrame()

    ingredients = []
    if result.recipe_structure:
        ingredients = [i.to_dict() for i in result.recipe_structure.ingredients]
    ingredients_df = format_ingredients_table(ingredients)

    explanation_html = format_explanation_html(
        result.explanation.to_dict() if result.explanation else {}
    )

    transcript = ""
    if show_transcript and result.transcription_confidence < 1.0:
        conf_pct = int(result.transcription_confidence * 100)
        transcript = (
            f"📢 Transcribed (confidence: {conf_pct}%):\n{result.input_text}"
        )

    return score_html, nutrition_df, ingredients_df, explanation_html, transcript


# ── Example Recipes ───────────────────────────────────────────

EXAMPLE_RECIPES = [
    [
        "Classic Fried Chicken: Take 4 chicken thighs and deep fry them in 3 cups of vegetable oil. "
        "Make a batter with 2 cups of white flour, 1 tablespoon of salt, and 1 cup of buttermilk. "
        "Serve with 2 cups of mashed potatoes mixed with 4 tablespoons of butter and heavy cream."
    ],
    [
        "Grilled Salmon Bowl: Grill 200 grams of salmon fillet. "
        "Serve over 1 cup of brown rice with 2 cups of steamed broccoli, "
        "1 avocado, 2 tablespoons of olive oil, and fresh lemon juice. "
        "Add 1 cup of spinach on the side."
    ],
    [
        "Pasta Carbonara: Cook 200g of spaghetti. In a pan, fry 150g of bacon. "
        "Mix 3 egg yolks with 100g of parmesan cheese and 1 cup of heavy cream. "
        "Combine everything and season generously with salt and black pepper."
    ],
    [
        "Lentil Veggie Soup: Simmer 2 cups of red lentils with 4 cups of vegetable broth. "
        "Add 2 carrots, 2 stalks of celery, 1 onion, 3 cloves of garlic, "
        "1 can of diced tomatoes, 1 teaspoon of cumin, and a handful of spinach. "
        "Season with a pinch of salt."
    ],
]


# ── Launch Function ───────────────────────────────────────────

def launch_gradio(share: bool = False, port: int = None):
    """Build and launch the Gradio interface.
    
    Args:
        share: Whether to create a public Gradio link
        port: Port to run on (auto-detected for Hugging Face Spaces)
    """
    import os
    
    # Auto-detect port for Hugging Face Spaces
    if port is None:
        port = int(os.getenv('GRADIO_SERVER_PORT', 7860))
    
    logger.info("Building Gradio interface...")

    css = """
    .score-panel { border-radius: 12px; }
    .tab-label { font-size: 1.1rem; }
    footer { display: none; }
    """

    with gr.Blocks(
        title="🥗 Recipe Health Analyzer",
        theme=gr.themes.Soft(primary_hue="green"),
        css=css,
    ) as demo:

        gr.Markdown(
            """
            # 🥗 Recipe Health Analyzer
            ### AI-powered nutritional analysis for spoken and written recipes
            *Pipeline: Speech Recognition → NLP → Nutrition Mapping → ML Classification → SHAP Explainability*
            ---
            """
        )

        with gr.Tabs():

            # ── Text Input Tab ───────────────────────────────
            with gr.TabItem("📝 Text Recipe", id="text_tab"):
                with gr.Row():
                    with gr.Column(scale=2):
                        text_input = gr.Textbox(
                            label="Recipe Text",
                            placeholder=(
                                "Enter your recipe here...\n"
                                "Include ingredients with quantities and cooking methods.\n\n"
                                "Example: '2 cups of butter, deep fried chicken thighs, "
                                "heavy cream sauce with 3 eggs...'"
                            ),
                            lines=8,
                            max_lines=20,
                        )
                        text_btn = gr.Button("🔬 Analyze Recipe", variant="primary", size="lg")
                        gr.Examples(
                            examples=EXAMPLE_RECIPES,
                            inputs=text_input,
                            label="📋 Example Recipes (click to load)",
                        )

                    with gr.Column(scale=3):
                        text_score_html = gr.HTML(label="Health Score")

            # ── Audio Input Tab ──────────────────────────────
            with gr.TabItem("🎙️ Audio Recipe", id="audio_tab"):
                with gr.Row():
                    with gr.Column(scale=2):
                        audio_input = gr.Audio(
                            label="Upload Recipe Audio",
                            type="filepath",
                            sources=["upload", "microphone"],
                        )
                        audio_btn = gr.Button("🎙️ Transcribe & Analyze", variant="primary", size="lg")
                        audio_transcript = gr.Textbox(
                            label="📢 Transcription",
                            lines=4,
                            interactive=False,
                            visible=True,
                        )

                    with gr.Column(scale=3):
                        audio_score_html = gr.HTML(label="Health Score")

        # ── Shared Results Section ───────────────────────────
        gr.Markdown("---")
        gr.Markdown("## 📊 Detailed Analysis")

        with gr.Row():
            with gr.Column():
                nutrition_table = gr.Dataframe(
                    label="Nutrition per Serving",
                    headers=["Nutrient", "Amount", "% Daily Value", "Status"],
                    interactive=False,
                )
            with gr.Column():
                ingredients_table = gr.Dataframe(
                    label="Identified Ingredients",
                    headers=["Ingredient", "Quantity", "Cooking Method"],
                    interactive=False,
                )

        explanation_html = gr.HTML(label="AI Explanation")

        # Shared output targets
        shared_outputs_text = [
            text_score_html, nutrition_table, ingredients_table,
            explanation_html,
            gr.Textbox(visible=False),  # transcript (unused for text)
        ]
        shared_outputs_audio = [
            audio_score_html, nutrition_table, ingredients_table,
            explanation_html, audio_transcript,
        ]

        # Wire buttons
        text_btn.click(
            fn=analyze_text_recipe,
            inputs=[text_input],
            outputs=[text_score_html, nutrition_table, ingredients_table, explanation_html,
                     gr.Textbox(visible=False)],
        )

        audio_btn.click(
            fn=analyze_audio_recipe,
            inputs=[audio_input],
            outputs=[audio_score_html, nutrition_table, ingredients_table,
                     explanation_html, audio_transcript],
        )

        gr.Markdown(
            """
            ---
            **Pipeline stages:** OpenAI Whisper (ASR) → spaCy NER (NLP) → USDA FoodData Central (Nutrition) → XGBoost (Classification) → SHAP (Explainability)
            """
        )

    logger.info(f"Launching Gradio on port {port}...")
    demo.launch(
        server_port=port,
        share=share,
        show_error=True,
        quiet=False,
        server_name="0.0.0.0",  # Required for Hugging Face Spaces
    )


if __name__ == "__main__":
    launch_gradio()
