# 🚀 Deploy to Hugging Face Spaces - Complete Guide

## Quick Deploy (3 Steps)

### Step 1: Create Space on Hugging Face Hub

1. Go to [huggingface.co/spaces](https://huggingface.co/spaces)
2. Click **"Create new Space"**
3. Fill in:
   - **Space name**: `recipe-health-analyzer`
   - **Owner**: Your username
   - **License**: MIT
   - **Space SDK**: Docker
   - **Visibility**: Public (or Private)
4. Click **"Create space"**

### Step 2: Push Your Code to HF Spaces

```bash
# Navigate to your project
cd recipe_health_ai

# Initialize git if not done
git init
git add .
git commit -m "🚀 Initial commit for HF Spaces"

# Add HF Spaces remote
git remote add space https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer

# Push to HF Spaces
git push -u space main

# Note: If error about 'main' vs 'master', use:
git push -u space master
```

### Step 3: Wait for Build & Deploy

1. Go to your Space URL: `https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer`
2. Watch the **"Build logs"** for build progress
3. Once complete (✅ green checkmark), your app is live!

**Your deployed app will be accessible at:**
```
https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer
```

---

## Prerequisites

✅ Files already created:
- ✅ `Dockerfile` - for HF Spaces Docker deployment
- ✅ `requirements.txt` - all dependencies
- ✅ `app.py` - configured for HF Spaces (Gradio default)
- ✅ `.gitignore` - excludes large files

---

## Authentication & Setup

### 1. Install Hugging Face CLI (Optional)

```bash
pip install huggingface-hub

# Login to Hugging Face
huggingface-cli login
# Enter your HF token from https://huggingface.co/settings/tokens
```

### 2. Set Your Username

Replace `YOUR_USERNAME` in commands below with your actual Hugging Face username.

Example: If username is `john_doe`, use:
```bash
https://huggingface.co/spaces/john_doe/recipe-health-analyzer
```

---

## Deployment Methods

### **Method A: Git Push (Recommended)**

```bash
cd recipe_health_ai

# 1. Create Space on HF Hub (via website)
# 2. Add remote
git remote add space https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer

# 3. Push code
git push -u space main
```

### **Method B: Using HF CLI**

```bash
# Install HF Hub
pip install huggingface-hub

# Login
huggingface-cli login

# Create and deploy
huggingface-cli repo create recipe-health-analyzer --type space --space-sdk docker

# Push files
cd recipe_health_ai
git remote remove space  # If already exists
git remote add space https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer
git push space main
```

### **Method C: Web Upload (Easiest for Small Projects)**

1. Go to your Space page
2. Click **"Files"** tab
3. Click **"Add file"** → **"Upload files"**
4. Upload all files from `recipe_health_ai/`

---

## File Structure for HF Spaces

Your Space should have this structure:

```
recipe_health_ai/
├── Dockerfile                    ✅ (already created)
├── requirements.txt              ✅ (already created)
├── app.py                        ✅ (already configured)
│
├── speech_module/
├── recipe_nlp/
├── nutrition_engine/
├── health_classifier/
├── interface/
│   └── gradio_app.py            ✅ (auto-launch)
├── utils/
└── tests/
```

---

## Configuration for HF Spaces

Your `app.py` is already configured! The key is:

```python
# In app.py main() function:
if args.interface == "cli":
    run_cli()
else:
    # Gradio web UI (default, required for HF Spaces)
    from interface.gradio_app import launch_gradio
    launch_gradio()
```

And in `interface/gradio_app.py`:

```python
def launch_gradio(share: bool = False, port: int = None):
    import os
    # Auto-detect port for Hugging Face Spaces
    if port is None:
        port = int(os.getenv('GRADIO_SERVER_PORT', 7860))
    
    # ... rest of code ...
    
    demo.launch(
        server_port=port,
        share=share,
        show_error=True,
        quiet=False,
        server_name="0.0.0.0",  # Required for HF Spaces
    )
```

---

## Troubleshooting

### ❌ "Build failed" error

**Check the build logs:**
1. Go to your Space page
2. Click **"Logs"** tab
3. Look for error messages

**Common fixes:**

| Error | Fix |
|-------|-----|
| `pip install ... failed` | Add package to `requirements.txt` and re-push |
| `ModuleNotFoundError` | Download spaCy model in Dockerfile (already done) |
| `Port already in use` | HF Spaces auto-assigns port, should work |
| `Out of memory` | Space is full - restart recommended |

### ❌ "App won't start"

```bash
# Test locally first
docker build -t recipe-health .
docker run -p 7860:7860 recipe-health
# Visit: http://localhost:7860
```

### ❌ "Large file warning"

HF Spaces has a 50GB max storage. Models are cached from:
- Hugging Face Hub (auto-cached)
- Transformers library (auto-cached)
- USDA API (no files)

These are downloaded at runtime, so no issue.

---

## Environment Variables (Optional)

Add custom settings via Space **Settings** → **Secrets**:

```
WHISPER_MODEL_SIZE=tiny          # For faster startup (base, small, tiny)
LOG_LEVEL=INFO
GRADIO_SHARE=false
```

In your code, these are read via `os.getenv()` - already configured in `utils/config.py`.

---

## Monitoring & Limits

**HF Spaces Free Tier:**
- ✅ Unlimited public spaces
- ✅ 2 vCPU cores
- ✅ 16GB RAM
- ✅ 50GB storage
- ⏱️ Auto-pause after 48 hours (set to 'persistent' if needed)

**Pro Tier (Optional):**
- Pay-as-you-go ($0.05/hour)
- No auto-pause
- GPU options available

---

## After Deployment

### 1. Stop Space from Auto-Pausing
1. Go to Space Settings
2. Select **"Always running"** (requires Pro account)
3. Or keep it paused (free tier, auto-wakes on visit)

### 2. Share Your Space

```
https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer
```

Share this link in:
- GitHub README.md
- Social media
- Portfolio

### 3. Enable GitHub Sync (Optional)

In Space Settings:
1. Go to **"Repository"** tab
2. Connect to your GitHub repo
3. Auto-deploy on GitHub push

---

## Custom Domain (Pro Feature)

If you have a custom domain:

1. Go to Space Settings
2. Add custom domain
3. Update DNS records

Example: `recipe-analyzer.yourdomain.com`

---

## Updating Your Space

### Update Code

```bash
cd recipe_health_ai

# Make changes
git add .
git commit -m "🔧 Update feature"
git push space main
```

HF Spaces auto-rebuilds and redeploys!

### Update Dependencies

Edit `requirements.txt`, then:
```bash
git add requirements.txt
git commit -m "📦 Update dependencies"
git push space main
```

---

## Analytics & Monitoring

In your Space page:
- **"Logs"** tab: View runtime logs
- **"Settings"** tab: See usage/stats
- **"Comments"** tab: Feedback from users

---

## Example: Complete Deploy Flow

```bash
# 1. Make sure you're in right directory
cd c:\Users\VIP\Desktop\recipe_health_ai

# 2. Initialize git (if not done)
git init
git add .
git commit -m "Initial commit"

# 3. Go to HuggingFace.co → Create new Space
#    Name: recipe-health-analyzer
#    SDK: Docker
#    Visibility: Public

# 4. Add HF remote
git remote add space https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer

# 5. Push code
git push -u space main

# 6. Watch build at:
#    https://huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer

# 7. Share deployed app link!
```

---

## Need Help?

- **HF Spaces Docs**: https://huggingface.co/docs/hub/spaces
- **Gradio Docs**: https://gradio.app/
- **GitHub Issues**: Create issue in your repo
- **HF Community Forum**: https://discuss.huggingface.co/

---

## Success Checklist ✅

- [ ] Created Space on HF Hub
- [ ] Pushed code via git
- [ ] Build completed successfully
- [ ] App loads at `huggingface.co/spaces/YOUR_USERNAME/recipe-health-analyzer`
- [ ] Text recipe analysis works
- [ ] Audio upload works
- [ ] Results display correctly
- [ ] Shared link with others

🎉 **Your Recipe Health Analyzer is now live on Hugging Face!**
