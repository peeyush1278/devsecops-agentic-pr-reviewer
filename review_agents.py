from typing import TypedDict, List, Dict
from google import genai
from langgraph.graph import StateGraph, END
from config import logger, GEMINI_API_KEY

# Define the state variables shared between nodes
class ReviewState(TypedDict):
    diff: str
    static_findings: List[Dict]
    security_feedback: str
    style_feedback: str
    final_review: str

def get_llm_client():
    """Helper to initialize the GenAI client. Returns None if key is missing."""
    if not GEMINI_API_KEY:
        return None
    # Initialize the modern Client
    return genai.Client(api_key=GEMINI_API_KEY)

def security_agent(state: ReviewState) -> Dict:
    """
    Analyzes code changes and static analysis findings specifically for security implications,
    vulnerabilities, and hardcoded variables.
    """
    logger.info("Security Agent reviewing code changes...")
    diff = state["diff"]
    findings = state["static_findings"]
    
    client = get_llm_client()
    if not client:
        # Fallback review if offline
        feedback = "⚠️ Security Review (Local scan matches):\n"
        if findings:
            for f in findings:
                feedback += f"- [{f['severity']}] {f['file']}:{f['line_number']} -> {f['rule_name']}: {f['description']}\n"
        else:
            feedback += "No static security issues identified by regex scanner."
        return {"security_feedback": feedback}

    findings_json = str(findings)
    prompt = f"""
You are a Lead Security Engineer reviewing a Pull Request diff.
You are given the raw git diff and the pre-computed static analysis findings.

STATIC ANALYSIS FINDINGS (from Semgrep/Regex):
{findings_json}

GIT DIFF:
```diff
{diff}
```

Write a brief, developer-friendly Security Review. 
Focus ONLY on security issues (e.g., hardcoded API keys, data sanitization issues, input validations, SQL injection, RCE). 
Mention line numbers if applicable. Keep it concise. Do not talk about coding style.
"""
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        return {"security_feedback": response.text}
    except Exception as e:
        logger.error(f"Security Agent LLM call failed: {e}")
        return {"security_feedback": "Failed to generate security feedback via LLM."}


def style_agent(state: ReviewState) -> Dict:
    """
    Analyzes code changes specifically for formatting, readability, best practices,
    DRY principles, and architecture.
    """
    logger.info("Style & Architecture Agent reviewing code changes...")
    diff = state["diff"]
    
    client = get_llm_client()
    if not client:
        return {"style_feedback": "Style & Architecture Review: Skipping detailed style suggestions (LLM is offline)."}

    prompt = f"""
You are a Senior Staff Engineer reviewing code style and architecture in a Pull Request.
You are given the git diff of the changes.

GIT DIFF:
```diff
{diff}
```

Write a brief, developer-friendly Code Style & Architecture Review.
Focus on:
1. Code readability and clean structure.
2. Best practices, correct typing, and error handling.
3. DRY principles and architectural soundness.

Be constructive and point out specific parts of the diff. Keep it concise. Do not talk about security issues.
"""
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        return {"style_feedback": response.text}
    except Exception as e:
        logger.error(f"Style Agent LLM call failed: {e}")
        return {"style_feedback": "Failed to generate style feedback via LLM."}


def consolidation_agent(state: ReviewState) -> Dict:
    """
    Consolidates the output from the Security and Style agents,
    producing a unified markdown PR comment review.
    """
    logger.info("Consolidation Agent formatting final review report...")
    security = state["security_feedback"]
    style = state["style_feedback"]
    findings = state["static_findings"]
    
    # Generate unified markdown comment
    comment_lines = []
    comment_lines.append("## 🤖 DevSecOps Code Review Report\n")
    comment_lines.append("Thank you for submitting this pull request! Here is a summary of findings from our multi-agent code analysis:\n")

    # Quick overview of static tool findings
    if findings:
        comment_lines.append("### 🔍 Static Security Scan Matches")
        for f in findings:
            emoji = "🚨" if f['severity'] in ("CRITICAL", "HIGH") else "⚠️"
            comment_lines.append(f"* {emoji} **{f['rule_name']}** in `{f['file']}` (Line {f['line_number']}): {f['description']}")
        comment_lines.append("")
    else:
        comment_lines.append("### 🔍 Static Security Scan Matches\n* No static scanner violations found.\n")

    # Append LLM Agent Feedbacks
    comment_lines.append("### 🔒 Security Audit")
    comment_lines.append(security.strip() + "\n")

    comment_lines.append("### 🛠️ Code Quality & Architecture")
    comment_lines.append(style.strip() + "\n")
    
    comment_lines.append("---")
    comment_lines.append("*Review generated by DevSecOps Agentic Reviewer (powered by LangGraph & Gemini).*")

    return {"final_review": "\n".join(comment_lines)}


# --- Build LangGraph StateGraph Workflow ---

def build_reviewer_graph() -> StateGraph:
    workflow = StateGraph(ReviewState)

    # Register nodes
    workflow.add_node("security_review", security_agent)
    workflow.add_node("style_review", style_agent)
    workflow.add_node("consolidation", consolidation_agent)

    # Set up parallel execution branches
    workflow.set_entry_point("security_review")
    workflow.add_edge("security_review", "style_review")
    workflow.add_edge("style_review", "consolidation")
    workflow.add_edge("consolidation", END)

    return workflow.compile()

def run_code_review(diff: str, static_findings: List[Dict]) -> str:
    """
    Executes the compiled LangGraph workflow over a code diff.
    Returns the consolidated markdown review.
    """
    graph = build_reviewer_graph()
    initial_state = {
        "diff": diff,
        "static_findings": static_findings,
        "security_feedback": "",
        "style_feedback": "",
        "final_review": ""
    }
    
    logger.info("Executing PR reviewer agent graph...")
    result = graph.invoke(initial_state)
    return result["final_review"]
