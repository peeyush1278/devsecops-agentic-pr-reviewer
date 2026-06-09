import requests
from config import logger, GITHUB_TOKEN

def get_pr_diff(owner: str, repo: str, pr_number: int) -> str:
    """
    Fetches the pull request diff from GitHub.
    Uses GITHUB_TOKEN if available; otherwise tries public retrieval.
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"
    headers = {
        "Accept": "application/vnd.github.v3.diff",  # Requests the raw diff instead of JSON metadata
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"

    logger.info(f"Fetching diff for {owner}/{repo} PR #{pr_number}...")
    try:
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code == 200:
            return response.text
        else:
            logger.error(f"Failed to fetch diff: {response.status_code} - {response.text}")
            return ""
    except Exception as e:
        logger.exception(f"Error fetching PR diff from GitHub: {e}")
        return ""

def post_pr_comment(owner: str, repo: str, pr_number: int, comment_body: str) -> bool:
    """
    Posts a single, consolidated comment onto the pull request.
    If GITHUB_TOKEN is missing, logs it to console and returns True (mocked).
    """
    if not GITHUB_TOKEN:
        logger.info("--- MOCK PR COMMENT OUTPUT ---")
        logger.info(f"\n{comment_body}")
        logger.info("------------------------------")
        logger.warning("No GITHUB_TOKEN found. Skiped posting to live GitHub PR.")
        return True

    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments"
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {GITHUB_TOKEN}",
    }
    payload = {
        "body": comment_body
    }

    logger.info(f"Posting review comment to {owner}/{repo} PR #{pr_number}...")
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        if response.status_code == 201:
            logger.info("Successfully posted review comment on GitHub!")
            return True
        else:
            logger.error(f"Failed to post comment: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        logger.exception(f"Error posting comment to GitHub: {e}")
        return False
