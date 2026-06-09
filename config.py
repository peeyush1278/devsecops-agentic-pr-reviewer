import os
import logging
from dotenv import load_dotenv

# Load variables from a .env file if it exists (great for local testing)
load_dotenv()

# Setup clean, human-readable console logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("pr_reviewer")

# Load configuration tokens from environment variables
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Fallback checking
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is missing! LLM review stages will fail unless a key is provided in the environment.")

if not GITHUB_TOKEN:
    logger.warning("GITHUB_TOKEN is missing! Writing comments to GitHub PRs will be skipped (mocked output only).")
