from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
from config import logger
import github_client
import analyzer
import review_agents

app = FastAPI(
    title="DevSecOps PR Reviewer Agent",
    description="FastAPI Webhook receiver that runs multi-agent code analysis using LangGraph and Gemini."
)

@app.get("/")
def read_root():
    return {"status": "online", "message": "DevSecOps PR Reviewer Webhook receiver is running."}

def process_pull_request_event(payload: dict):
    """
    Executes the background code analysis and comment posting.
    This runs asynchronously to prevent GitHub webhook timeouts.
    """
    try:
        action = payload.get("action")
        pr_data = payload.get("pull_request", {})
        repo_data = payload.get("repository", {})
        
        pr_number = pr_data.get("number")
        repo_name = repo_data.get("name")
        owner_name = repo_data.get("owner", {}).get("login")

        if not all([pr_number, repo_name, owner_name]):
            logger.error("Invalid webhook payload structure. Missing PR number, repo name, or owner.")
            return

        logger.info(f"Background processing started for {owner_name}/{repo_name} PR #{pr_number} (Action: {action})")

        # 1. Fetch raw diff from GitHub API
        diff_content = github_client.get_pr_diff(owner_name, repo_name, pr_number)
        if not diff_content:
            logger.warning("No diff found or retrieved. Terminating review execution.")
            return

        # 2. Run static security regex scans and check for Semgrep
        static_findings = analyzer.analyze_diff_changes(diff_content)
        logger.info(f"Static analyzer completed. Found {len(static_findings)} matches.")

        # 3. Invoke LangGraph multi-agent review workflow
        final_review = review_agents.run_code_review(diff_content, static_findings)

        # 4. Post final comment review back to the Pull Request
        github_client.post_pr_comment(owner_name, repo_name, pr_number, final_review)

    except Exception as e:
        logger.exception(f"Fatal error in background task processing: {e}")

@app.post("/webhook")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Endpoint that receives GitHub Webhook events.
    Verifies event type and schedules PR code reviews in the background.
    """
    # Read the request body
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Detect the GitHub event type headers
    event_type = request.headers.get("X-GitHub-Event", "ping")

    if event_type == "ping":
        logger.info("Received ping event from GitHub. Webhook verification successful.")
        return {"message": "pong"}

    elif event_type == "pull_request":
        action = payload.get("action")
        # Trigger review for new PRs or when new commits are pushed (synchronize)
        if action in ["opened", "synchronize", "reopened"]:
            background_tasks.add_task(process_pull_request_event, payload)
            return {"status": "enqueued", "message": "Pull Request code review scheduled in background."}
        else:
            return {"status": "ignored", "message": f"PR action '{action}' is not configured for automatic review."}

    else:
        logger.info(f"Ignored non-PR event type: {event_type}")
        return {"status": "ignored", "message": f"Event type '{event_type}' is not handled."}

if __name__ == "__main__":
    import uvicorn
    # Boot the server locally on port 8000 with auto-reload active
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

