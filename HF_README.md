# 🥗 Recipe Health Analyzer

AI-powered nutritional analysis for spoken and written recipes using a complete ML pipeline.

## Features

- **📝 Text Recipe Input**: Paste or type recipe ingredients and cooking methods
- **🎙️ Audio Recipe Input**: Record or upload audio recipes for automatic transcription
- **📊 Nutritional Analysis**: Get per-serving nutrition facts (calories, macros, micronutrients)
- **🤖 AI Classification**: Automatic recipe health classification (Healthy / Moderately Healthy / Unhealthy)
- **🔍 Explainable AI**: SHAP-based explanations showing which factors affect health score
- **💡 Smart Suggestions**: Personalized cooking method recommendations

## Pipeline Architecture

```
Speech Recognition (Whisper)
         ↓
NLP Extraction (spaCy + BERT-NER)
         ↓
Nutrition Mapping (USDA FoodData Central)
         ↓
Feature Engineering
         ↓
Health Classification (XGBoost)
         ↓
SHAP Explainability
```

## Models & Data

- **Speech**: OpenAI Whisper (base model)
- **NLP**: spaCy (en_core_web_sm) + BERT-NER
- **Nutrition**: USDA FoodData Central API
- **Classification**: XGBoost trained on ~5000 recipes
- **Explainability**: SHAP kernel explainer

## Installation (Local)

```bash
# Clone repository
git clone <repo-url>
cd recipe_health_ai/recipe_health_ai

# Install dependencies
pip install -r requirements.txt

# Download NLP models
python -m spacy download en_core_web_sm

# Run Gradio app
python app.py
```

The app will launch at `http://localhost:7860`

## Usage

### Via Gradio Web UI
```bash
python app.py
```
Opens interactive web interface with text and audio input tabs

### Via CLI (Local Testing)
```bash
python app.py --interface cli

# Or single-shot analysis
python app.py --input text --text "2 cups butter, fried chicken"
python app.py --input audio --file recipe.wav --json
```

## Example Recipes

The interface includes built-in examples:
- **Fried Chicken**: Unhealthy (deep-fried, high saturated fat)
- **Grilled Salmon Bowl**: Healthy (lean protein, whole grains, vegetables)
- **Pasta Carbonara**: Moderately Healthy (high fat/sodium but protein-rich)
- **Lentil Soup**: Healthy (plant-based, high fiber)

## API Response Format

```json
{
  "input_text": "recipe text...",
  "label": "Healthy",
  "health_score": 8,
  "probabilities": {
    "Healthy": 0.75,
    "Moderately Healthy": 0.20,
    "Unhealthy": 0.05
  },
  "nutrition_per_serving": {
    "calories": 450,
    "total_fat": 12.5,
    "saturated_fat": 3.0,
    "protein": 35.0,
    "carbohydrates": 42.0,
    "sugar": 5.0,
    "fiber": 8.0,
    "sodium": 650
  },
  "explanation": {
    "factors": [...],
    "suggestions": [...]
  }
}
```

## Performance

- **Processing Time**: 2-5 seconds per recipe (text), 5-10 seconds (audio with transcription)
- **Accuracy**: ~88% on health classification test set
- **Model Size**: ~500MB (mostly Whisper + transformer models)

## Limitations

- Audio processing requires English recipes
- USDA database limited to ~80% ingredient coverage
- Health score is educational, not medical advice
- Maximum audio file: 5 minutes

## Project Structure

```
recipe_health_ai/
├── app.py                    # Main pipeline & Gradio launcher
├── requirements.txt          # Dependencies
├── train.py                  # Model training script
│
├── speech_module/            # Audio transcription (Whisper)
│   └── transcriber.py
├── recipe_nlp/               # Ingredient extraction (spaCy + NER)
│   ├── extractor.py
│   └── parser.py
├── nutrition_engine/         # Macro/micronutrient calculation
│   ├── mapper.py
│   └── usda_client.py
├── health_classifier/        # Health score prediction (XGBoost)
│   ├── model.py
│   ├── explainer.py          # SHAP explanations
│   └── feature_engineering.py
├── interface/                # Gradio UI
│   └── gradio_app.py
├── utils/                    # Config, logging
│   ├── config.py
│   └── logger.py
└── tests/                    # Unit tests
```

## Environment Variables

Optional environment variables (all have sensible defaults):

```bash
# Model configuration
WHISPER_MODEL_SIZE=base          # tiny, base, small, medium, large
WHISPER_DEVICE=cpu               # cpu or cuda
CLASSIFIER_MODEL_PATH=           # Path to trained model

# Logging
LOG_LEVEL=INFO

# API keys (if using external nutrition data)
USDA_API_KEY=                    # From https://fdc.nal.usda.gov/api-key/
```

## Troubleshooting

### "ModuleNotFoundError: No module named 'gradio'"
Install dependencies: `pip install -r requirements.txt`

### "No module named 'spacy' model"
Download spaCy model: `python -m spacy download en_core_web_sm`

### Slow audio processing
- Use smaller Whisper model: Set `WHISPER_MODEL_SIZE=tiny` in environment
- Use GPU if available: Set `WHISPER_DEVICE=cuda` (requires CUDA toolkit)

### USDA API rate limiting
Default caching is enabled. Ensure `models/` directory has write permissions.

## Development

```bash
# Run tests
pytest tests/

# Format code
black recipe_health_ai/

# Type checking
mypy recipe_health_ai/ --ignore-missing-imports
```

## Training Custom Classifier

See [train.py](train.py) for retraining the health classifier on your own labeled dataset.

## Citation

If you use this project, please cite:
```
Recipe Health Analyzer v1.0 (2024)
Multi-stage ML pipeline for recipe nutritional analysis and health classification
```

## License

MIT License - See LICENSE file for details

## Contact & Support

- **Issues**: Report bugs on GitHub Issues
- **Discussions**: Use GitHub Discussions for feature requests
- **Email**: support@example.com

---

**Made with ❤️ using ML, Nutrition Science, and Gradio**
