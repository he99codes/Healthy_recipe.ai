# 📦 Deploy to GitHub - Complete Guide

## Step 1: Create GitHub Repository

### 1a. Via GitHub Web Interface (Easiest)

1. Go to [github.com/new](https://github.com/new)
2. Fill in:
   - **Repository name**: `recipe-health-ai`
   - **Description**: `AI-powered nutritional analysis for recipes`
   - **Visibility**: Public
   - **Add .gitignore**: Python (we have one already)
   - **Add LICENSE**: MIT (we have one already)
3. Click **"Create repository"**

### 1b. Via GitHub CLI

```bash
# Install GH CLI: https://cli.github.com/

gh repo create recipe-health-ai \
  --public \
  --description "AI-powered nutritional analysis for recipes" \
  --source=. \
  --remote=origin \
  --push
```

---

## Step 2: Push Code to GitHub

```bash
# Navigate to project root
cd c:\Users\VIP\Desktop\recipe_health_ai

# Initialize git (if not already done)
git init

# Add all files
git add .

# First commit
git commit -m "🎉 Initial commit: Recipe Health Analyzer

- Multi-stage ML pipeline
- Speech recognition + NLP + Nutrition analysis
- Health classification with SHAP explainability
- Gradio web interface
- Ready for HF Spaces & Docker deployment"

# Add GitHub remote (replace YOUR_USERNAME)
git remote add origin https://github.com/YOUR_USERNAME/recipe-health-ai.git

# Rename branch to main (if needed)
git branch -M main

# Push to GitHub
git push -u origin main
```

---

## Step 3: Make Your First Release

```bash
# Create a tag for version 1.0.0
git tag -a v1.0.0 -m "Initial release: Recipe Health Analyzer v1.0.0

Features:
- Text recipe analysis
- Audio recipe transcription
- Nutritional analysis with USDA data
- AI health classification
- SHAP-based explanations
- Gradio web UI"

# Push tags to GitHub
git push origin v1.0.0
```

Then on GitHub:
1. Go to **"Releases"** tab
2. Your tag appears as a **"Draft release"**
3. Click **"Generate release notes"**
4. Click **"Publish"**

---

## Repository Settings

### 1. Configure Branch Protection

1. Go to **Settings** → **"Branches"**
2. Click **"Add rule"** under Branch protection rules
3. Apply to: `main`
4. Enable:
   - ✅ Require pull request reviews before merging
   - ✅ Require status checks to pass
   - ✅ Require branches to be up to date
5. Click **"Create"**

### 2. Setup GitHub Actions (CI/CD)

Your workflows are already created in `.github/workflows/`:

- **`tests.yml`** - Runs pytest on every push
- **`lint.yml`** - Runs code quality checks

View results in **"Actions"** tab after pushing code.

### 3. Add Topics

1. Go to **Settings** → Scroll to **"About"**
2. Add topics:
   - `recipe-analysis`
   - `machine-learning`
   - `nlp`
   - `gradio`
   - `huggingface-spaces`

### 4. Update Repository Description

In **Settings** → **"General"**:
- **Description**: "🥗 AI-powered nutritional analysis for recipes with explainable health classification"
- **Website**: (optional, add HF Spaces link after deployment)

---

## Readme & Documentation

### Update root README

Add deployment links to [README.md](../recipe_health_ai/README.md):

```markdown
## 🚀 Quick Links

- **[Live Demo](https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer)** on Hugging Face Spaces
- **[GitHub Repository](https://github.com/YOUR_USERNAME/recipe-health-ai)** 
- **[Deploy to HF Spaces](DEPLOY_HF_SPACES.md)** guide
- **[Deploy to GitHub](DEPLOY_GITHUB.md)** guide
```

### Create Additional Docs

```bash
# Architecture documentation
docs/ARCHITECTURE.md

# API reference
docs/API.md

# Training guide
docs/TRAINING.md
```

---

## GitHub Collaboration Features

### Enable Discussions

1. Go to **Settings** → **"Features"**
2. Enable **"Discussions"**
3. This allows users to ask questions and share ideas

### Setup GitHub Pages (Optional)

Publish documentation:

1. Create `docs/` folder with markdown files
2. Go to **Settings** → **"Pages"**
3. Select **"Deploy from a branch"**
4. Branch: `main`, Folder: `docs/`
5. Documentation available at: `username.github.io/recipe-health-ai`

---

## Contributing Guidelines

Already created: [CONTRIBUTING.md](../recipe_health_ai/CONTRIBUTING.md)

Users can contribute by:

1. **Reporting issues**: Use [bug report template](.github/ISSUE_TEMPLATE/bug_report.md)
2. **Requesting features**: Use [feature request template](.github/ISSUE_TEMPLATE/feature_request.md)
3. **Submitting code**: Follow [PR template](.github/pull_request_template.md)

---

## Workflow: Daily Development

```bash
# 1. Pull latest changes
git pull origin main

# 2. Create feature branch
git checkout -b feature/your-feature-name

# 3. Make changes
# ... edit files ...

# 4. Test locally
pytest tests/ -v

# 5. Format code
black recipe_health_ai/
isort recipe_health_ai/

# 6. Commit changes
git add .
git commit -m "🎉 Add your feature description"

# 7. Push branch
git push origin feature/your-feature-name

# 8. Open Pull Request on GitHub
# ... GitHub will show a prompt to open PR ...

# 9. Once merged, delete branch
git branch -d feature/your-feature-name
```

---

## Release Management

### Versioning Scheme

Follow [Semantic Versioning](https://semver.org/):
- **MAJOR** (x.0.0): Breaking changes
- **MINOR** (0.x.0): New features (backwards-compatible)
- **PATCH** (0.0.x): Bug fixes

### Release Checklist

Before each release:

```bash
# 1. Update version in code
# (Update in app.py docstring, setup.py if exists, etc.)

# 2. Update CHANGELOG.md
# Document all changes since last release

# 3. Run all tests
pytest tests/ -v --cov=.

# 4. Create commit
git add .
git commit -m "🔖 Release v1.1.0"

# 5. Create tag
git tag -a v1.1.0 -m "Release v1.1.0

## Features
- Feature 1
- Feature 2

## Bug Fixes  
- Fix 1
- Fix 2"

# 6. Push commit and tag
git push origin main
git push origin v1.1.0

# 7. Create release on GitHub
# (Copy changelog to release notes)
```

---

## GitHub Badges

Add to your README.md:

```markdown
# 🥗 Recipe Health Analyzer

[![GitHub License](https://img.shields.io/github/license/YOUR_USERNAME/recipe-health-ai?style=flat-square)](LICENSE)
[![GitHub Stars](https://img.shields.io/github/stars/YOUR_USERNAME/recipe-health-ai?style=flat-square)](https://github.com/YOUR_USERNAME/recipe-health-ai)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9+-blue?style=flat-square)](https://www.python.org/)
[![Black Code Style](https://img.shields.io/badge/code%20style-black-000000?style=flat-square)](https://github.com/psf/black)
[![Tests Status](https://img.shields.io/github/actions/workflow/status/YOUR_USERNAME/recipe-health-ai/tests.yml?style=flat-square)](https://github.com/YOUR_USERNAME/recipe-health-ai/actions)
```

---

## Automation: Auto-Deploy to Multiple Platforms

### Option 1: Sync GitHub ↔ HF Spaces

1. Go to your HF Space settings
2. Click **"Link to repository"**
3. Select your GitHub repo
4. Enable **"Sync on push"**

Now every GitHub push auto-deploys to HF Spaces!

### Option 2: GitHub Actions → Deploy Anywhere

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy to HF Spaces

on:
  push:
    tags:
      - 'v*'

jobs:
  deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Push to HF Spaces
      run: |
        git remote add space https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer
        git push space main --force
```

---

## Monitoring & Statistics

### View Repository Stats

In your GitHub repo:

- **"Insights"** tab: View commits, contributors, forks
- **"Traffic"** graph: See visitor statistics
- **"Network"** graph: See fork and merge activity

### Setup GitHub Analytics

Tools to track usage:
- [GitHub API](https://docs.github.com/en/rest) for custom scripts
- [Insights Dashboard](https://github.com/YOUR_USERNAME/recipe-health-ai/pulse) for overview
- [Traffic page](https://github.com/YOUR_USERNAME/recipe-health-ai/traffic) for visitors

---

## Troubleshooting

### ❌ "Repository already exists"

If you're adding to an existing repo:

```bash
git remote remove origin  # Remove old remote
git remote add origin https://github.com/YOUR_USERNAME/recipe-health-ai.git
git push -u origin main
```

### ❌ Large files in .git history

```bash
# Check what's in git history
git gc --aggressive
git count-objects -v

# If model files are committed, remove them:
git filter-branch --tree-filter 'rm -f models/*.pkl' HEAD
git push -f origin main
```

### ❌ "Permission denied" on push

```bash
# 1. Check your SSH key is set up
ssh -T git@github.com

# 2. Or use HTTPS with personal token
git remote set-url origin https://github.com/YOUR_USERNAME/recipe-health-ai.git
```

---

## Success Checklist ✅

- [ ] Repository created on GitHub
- [ ] Code pushed to `main` branch
- [ ] LICENSE file present
- [ ] .gitignore configured
- [ ] README.md with badges
- [ ] CONTRIBUTING.md for developers
- [ ] GitHub Actions workflows running
- [ ] First release tagged (v1.0.0)
- [ ] Topics added to repository
- [ ] Discussions enabled
- [ ] Connected to HF Spaces (optional)

---

## Next Steps

1. **Share your repo**: Post on Reddit, Twitter, HN
2. **Create documentation**: Add `docs/` folder
3. **Setup Discord/Discussions**: For community support
4. **Add examples**: Show usage in README
5. **Gather feedback**: Create issues and PRs
6. **Plan future releases**: Create GitHub Projects board

---

## Useful GitHub Links

- [GitHub Docs](https://docs.github.com/)
- [Write Markdown](https://docs.github.com/en/github/writing-on-github)
- [Keyboard Shortcuts](https://docs.github.com/en/get-started/using-github/keyboard-shortcuts)
- [GitHub CLI](https://cli.github.com/)

🎉 **Your project is now on GitHub! Share it with the world!**
