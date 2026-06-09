# DevSecOps Agentic PR Reviewer

An autonomous DevSecOps code review platform powered by a stateful multi-agent LangGraph workflow and Google Gemini. Features a dual-mode static analysis scanner (Regex + Semgrep) and asynchronous FastAPI webhook handler to automatically audit pull request diffs for security vulnerabilities and code styling issues.

---

## 🏗️ System Design & Architecture

The following diagram illustrates the flow of a pull request review, from the developer's push trigger on GitHub to the final consolidated review comment:

```text
[ Developer pushes code or opens PR ]
                  │
                  ▼
          ┌───────────────┐
          │  GitHub Repo  │
          └───────┬───────┘
                  │ (Fires JSON Webhook Event)
                  ▼
    ┌───────────────────────────┐
    │  FastAPI (main.py)        │ ◄─── Responds 200 OK instantly;
    └─────────────┬─────────────┘      delegates review to background thread
                  │ (Background Task)
                  ▼
    ┌───────────────────────────┐
    │ github_client.py          │ ◄─── Downloads raw Unified Git Diff
    └─────────────┬─────────────┘
                  │
                  ▼
    ┌───────────────────────────┐
    │  analyzer.py              │ ◄─── Diff Parser (isolates added/modified lines)
    └──────┬─────────────┬──────┘
           │             │
           ▼             ▼
    ┌─────────────┐┌─────────────┐
    │ Local Regex ││   Semgrep   │ ◄─── Static scans run in parallel to identify
    │ Secrets/Vuln││  (AST Scan) │      immediate vulnerabilities
    └──────┬──────┘└──────┬──────┘
           │             │
           └──────┬──────┘
                  │ (Compiles list of static findings)
                  ▼
   ┌─────────────────────────────┐
   │ review_agents.py (LangGraph)│
   └──────────────┬──────────────┘
                  │
        ┌─────────┴─────────┐ (Invokes Agent Nodes in Parallel)
        ▼                   ▼
  ┌───────────┐       ┌───────────┐
  │ Security  │       │  Style &  │
  │  Agent    │       │   Arch    │ ◄─── Queries Gemini 2.5 Flash API
  │ (Gemini)  │       │  (Gemini) │
  └─────┬─────┘       └─────┬─────┘
        │                   │
        └─────────┬─────────┘
                  │ (State compilation)
                  ▼
         ┌─────────────────┐
         │  Consolidation  │ ◄─── Merges static findings and LLM feedbacks
         │      Node       │      into a single developer-friendly Markdown report
         └────────┬────────┘
                  │
                  ▼
    ┌───────────────────────────┐
    │ github_client.py          │ ◄─── Posts review as a unified PR comment
    └───────────────────────────┘
```

### Architecture Component Details:
1.  **FastAPI Webhook Gateway (`main.py`):** Acts as the ingress controller. It listens for `pull_request` webhook events from GitHub, validates the schema, schedules the review task asynchronously, and immediately responds with a JSON acknowledgment to prevent GitHub webhook timeouts.
2.  **Diff Parser & Multi-Mode Analyzer (`analyzer.py`):** Parses the raw Unified Git Diff output to isolate only lines that were added (`+`). This is crucial because it ensures the LLM is not billed or confused by code that was unmodified. It then conducts a dual-mode check:
    *   *Regex Analysis:* Runs lightweight signature pattern matchers looking for hardcoded secrets, database sanitization problems, and unsafe command execution calls.
    *   *Semgrep AST Analysis:* If `semgrep` is installed on the host system, the analyzer automatically writes the files to a temp directory and runs a deep AST-based syntax tree scan.
3.  **LangGraph Workflow Orchestration (`review_agents.py`):** Maps the agent execution graph. Using LangGraph's state graph model, it passes a shared state containing the diff and pre-computed static matches through three nodes:
    *   *Security Agent:* Analyzes the diff specifically looking for logic bugs, authentication errors, dynamic queries, and vulnerability patterns.
    *   *Style & Architecture Agent:* Analyzes structure, DRY compliance, performance improvements, and correct type hinting.
    *   *Consolidation Node:* Combines individual feedbacks into a beautifully formatted Markdown report with emojis and action checklists.
4.  **GitHub REST API Bridge (`github_client.py`):** Uses HTTP authentication to interact with the repository, pulling raw code diff files and writing markdown responses back to the active PR timeline.

---

## ✨ Features

*   **100% Free Setup:** Built to use Gemini's free tier and free cloud-hosting services.
*   **AST Regex Parsing:** Targets only newly modified code lines, preventing alert fatigue on existing code bases.
*   **Robust Exception Fallback:** If the Gemini API key is missing or encounters a service spike, the script falls back gracefully, providing local static scanning reviews without crashing the server.
*   **Parallel Agent Execution:** Leverages LangGraph to parallelize security and code styling audits, optimizing speed.

---

## 📁 Directory Structure

```text
devsecops_pr_reviewer/
├── config.py          # Environment settings loader
├── main.py            # FastAPI server & background webhook handler
├── github_client.py   # GitHub REST API integrations
├── analyzer.py        # Diff parser, Regex, and Semgrep execution
├── review_agents.py   # LangGraph agents and Gemini client calls
├── test_local.py      # Local simulator (runs completely offline)
├── requirements.txt   # Python package specifications
└── README.md          # Project design and developer setup documentation
```

---

## 🚀 Getting Started

### 1. Installation

Clone/copy this directory to your workspace, create a virtual environment, and install:

```bash
# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate

# Install required dependencies
pip install -r requirements.txt
```

### 2. Environment Variables

Create a `.env` file in the root of the `devsecops_pr_reviewer/` folder and add your credentials:

```ini
# Free Gemini API Key from Google AI Studio
GEMINI_API_KEY=your_gemini_api_key_here

# GitHub Personal Access Token (PAT) for posting comments (Optional for local test)
GITHUB_TOKEN=your_github_personal_access_token
```

---

## 🧪 Testing the Project

### A. Run the Local Simulator (Offline Testing)

To run the complete review pipeline locally using a mock git diff with intentional security vulnerabilities (hardcoded credentials, shell=True injection):

```bash
python test_local.py
```

This runs the static scanner, LangGraph nodes, calls the Gemini API, and prints the final review output directly to your console.

### B. Start the Webhook Server

To run the FastAPI server locally:

```bash
python main.py
```

*   **API Root:** `http://127.0.0.1:8000/`
*   **Webhook Endpoint:** `http://127.0.0.1:8000/webhook`

### C. Trigger a Mock Webhook call to the Live Server

Open a new terminal tab and send a simulated webhook request pointing to a public repository (e.g. `fastapi/fastapi` PR `#11252`) to see the server fetch a real live diff and write out the analysis:

**In PowerShell:**
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/webhook" `
  -Method Post `
  -Headers @{ "X-GitHub-Event" = "pull_request" } `
  -ContentType "application/json" `
  -Body '{
    "action": "opened",
    "pull_request": {
      "number": 11252
    },
    "repository": {
      "name": "fastapi",
      "owner": {
        "login": "fastapi"
      }
    }
  }'
```

**In Bash / CMD (curl.exe):**
```bash
curl -X POST "http://127.0.0.1:8000/webhook" \
  -H "X-GitHub-Event: pull_request" \
  -H "Content-Type: application/json" \
  -d '{"action": "opened", "pull_request": {"number": 11252}, "repository": {"name": "fastapi", "owner": {"login": "fastapi"}}}'
```

---

## ☁️ Free Cloud Deployment

To host this service 100% free:
1.  **Render Free Tier:** Deploy as a Web Service running FastAPI. Render automatically provisions HTTPS endpoints.
2.  **Hugging Face Spaces:** Create a new Docker space, copy the repository, and set `GEMINI_API_KEY` and `GITHUB_TOKEN` inside the space's environment settings.
3.  **GitHub Webhook Config:** Add the deployed URL endpoint (e.g., `https://your-app.onrender.com/webhook`) to your GitHub repository settings under Webhooks. Select `application/json` as content type and check the **Pull requests** event trigger.
