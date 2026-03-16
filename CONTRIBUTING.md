# Contributing to Recipe Health Analyzer

Thank you for your interest in contributing! This document provides guidelines and instructions for contributing.

## Code of Conduct

We are committed to providing a welcoming and inclusive environment for all contributors. Please be respectful and constructive in all interactions.

## How to Contribute

### Reporting Bugs

Before creating a bug report, check the [issues page](../../issues) as you might find out that you don't need to create one. When creating a bug report, please include:

- **Clear descriptive title**
- **Exact steps to reproduce** the problem
- **Specific examples** to demonstrate the steps
- **Observed behavior** and **expected behavior**
- **Screenshots or GIFs** if applicable
- **Your environment**: Python version, OS, GPU/CPU, etc.

### Suggesting Enhancements

Enhancement suggestions are tracked as GitHub issues. Create an issue and provide:

- **Clear descriptive title**
- **Detailed description** of the suggested enhancement
- **Step-by-step description** of the suggested enhancement
- **Specific examples** to demonstrate the steps
- **Why this enhancement would be useful**

### Creating Pull Requests

1. **Fork the repository** and create your branch from `develop`
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Follow the code style**
   - Use black for formatting: `black recipe_health_ai/`
   - Use isort for imports: `isort recipe_health_ai/`
   - Follow PEP 8 guidelines
   - Add docstrings to functions and classes

3. **Write tests** for your changes
   ```bash
   # Run tests
   pytest tests/ -v
   
   # Check coverage
   pytest tests/ --cov=. --cov-report=html --cov-report=term
   ```

4. **Update documentation**
   - Update README.md if behavior changes
   - Add docstrings to new functions
   - Update config documentation if adding new parameters

5. **Commit messages** should be:
   - Clear and descriptive
   - Written in imperative mood ("Add feature" not "Added feature")
   - Start with a relevant emoji:
     - 🎉 New feature
     - 🐛 Bug fix
     - 📝 Documentation
     - ♻️ Refactoring
     - ⚡ Performance improvement
     - 🧪 Tests
     - 🔐 Security

   Example:
   ```
   🎉 Add support for dietary preferences
   
   - Added vegetarian/vegan recipe classification
   - Updated nutrition mapping for plant-based foods
   - Added tests for dietary preference module
   ```

6. **Push to your branch** and **create a Pull Request**
   ```bash
   git push origin feature/your-feature-name
   ```

### Pull Request Review Process

1. At least one maintainer review required
2. All CI checks must pass (tests, linting, coverage)
3. At least 85% test coverage for new code
4. No merge conflicts with `develop` branch

---

## Development Setup

### Environment Setup

```bash
# Clone your fork
git clone https://github.com/your-username/recipe_health_ai.git
cd recipe_health_ai

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
cd recipe_health_ai
pip install -r requirements.txt
pip install pytest pytest-cov black isort flake8 pylint

# Download required models
python -m spacy download en_core_web_sm
```

### Development Workflow

```bash
# 1. Make your changes
# 2. Format code
black recipe_health_ai/
isort recipe_health_ai/

# 3. Run tests
pytest tests/ -v

# 4. Check code quality
flake8 recipe_health_ai/ --count --statistics
pylint recipe_health_ai/

# 5. Check coverage
pytest tests/ --cov=recipe_health_ai --cov-report=html

# 6. Commit and push
git add .
git commit -m "🎉 Your feature description"
git push origin feature/your-feature-name
```

---

## Project Structure

When adding new features:

- **New module**: Create folder in appropriate location (e.g., `recipe_health_ai/new_module/`)
- **Tests**: Add corresponding test file in `tests/test_new_module.py`
- **Config**: Add configuration to `utils/config.py` if needed
- **Documentation**: Update relevant docs

---

## Testing Guidelines

### Write Tests For:
- ✅ New functions and methods
- ✅ Bug fixes (regression tests)
- ✅ Edge cases and error handling
- ✅ Integration between modules

### Test Standards:
- Minimum 85% coverage for new code
- Use descriptive test names: `test_function_name_with_condition`
- Use pytest fixtures for common setup
- Mock external API calls (USDA, HF models)

Example:
```python
def test_calculate_health_score_with_high_fat():
    """Test health score calculation for high-fat recipe."""
    nutrition = {"total_fat": 80, "protein": 20, ...}
    score = calculate_health_score(nutrition)
    assert score < 5  # Unhealthy
```

---

## Documentation

### When to Update Docs

- [ ] README.md - If user-facing behavior changes
- [ ] Docstrings - For all public functions/classes
- [ ] Comments - For complex logic
- [ ] CHANGELOG.md - For all changes (created per release)

### Documentation Format

Use Google-style docstrings:
```python
def analyze_recipe(recipe_text: str, language: str = "en") -> PipelineResult:
    """Analyze recipe health for given recipe text.
    
    Args:
        recipe_text: Raw recipe text with ingredients and methods.
        language: Language code (e.g., 'en', 'es'). Defaults to 'en'.
    
    Returns:
        PipelineResult containing:
            - input_text: Original recipe text
            - label: Health classification
            - health_score: Score 0-10
            - nutrition: Nutrition facts
            - explanation: SHAP explanation
    
    Raises:
        ValueError: If recipe_text is empty or None.
        LanguageNotSupportedError: If language is not supported.
    
    Example:
        >>> pipeline = RecipeHealthPipeline()
        >>> result = pipeline.analyze_text("butter fried chicken")
        >>> print(f"Score: {result.health_score}/10")
        Score: 3/10
    """
```

---

## Performance & Optimization

If improving performance:
- [ ] Include benchmark results (before/after)
- [ ] Test on different hardware (CPU, GPU)
- [ ] Document any memory/compute trade-offs
- [ ] Add performance tests

Example:
```python
def test_performance_text_analysis():
    """Ensure text analysis completes in < 5 seconds."""
    import time
    start = time.time()
    pipeline = RecipeHealthPipeline()
    result = pipeline.analyze_text("2 cups butter, fried chicken")
    elapsed = time.time() - start
    assert elapsed < 5.0
```

---

## Deployment-Specific Changes

### For Hugging Face Spaces:
- Test with `GRADIO_SERVER_PORT` environment variable
- Ensure all large models are lazily loaded
- Add memory profiling for startup time

### For Docker:
- Update Dockerfile with new dependencies
- Test image build locally
- Document any new environment variables

---

## Release Process

Releases follow [Semantic Versioning](https://semver.org/):

- **MAJOR** (x.0.0): Breaking changes
- **MINOR** (0.x.0): New features (backward compatible)
- **PATCH** (0.0.x): Bug fixes

Process:
1. Create release branch: `release/v1.2.3`
2. Update version in code
3. Update CHANGELOG.md
4. Create GitHub release with release notes
5. Merge to main

---

## Questions?

- 💬 Ask in [GitHub Discussions](../../discussions)
- 🐛 Report bugs in [Issues](../../issues)
- 📧 Email: development@example.com

---

## Recognition

Contributors will be recognized in:
- README.md contributors section
- GitHub contributors page
- Release notes for significant contributions

Thank you for contributing! 🎉
