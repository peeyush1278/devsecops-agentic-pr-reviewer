import re
import os
import shutil
import tempfile
import subprocess
import json
from config import logger

def parse_diff(diff_content: str) -> dict:
    """
    Parses a unified git diff and extracts newly added lines for each modified file.
    Returns a dictionary mapping file path -> string containing only the newly added lines.
    """
    if not diff_content:
        return {}

    files_added_lines = {}
    current_file = None
    added_lines_accumulator = []

    for line in diff_content.splitlines():
        # Identify the target file being modified
        if line.startswith("+++ b/"):
            # If we were already tracking a file, save its compiled changes
            if current_file and added_lines_accumulator:
                files_added_lines[current_file] = "\n".join(added_lines_accumulator)
            
            current_file = line[6:]  # Strip '+++ b/' to get relative path
            added_lines_accumulator = []
        elif line.startswith("+++ "):
            # Fallback for weird diff structures
            if current_file and added_lines_accumulator:
                files_added_lines[current_file] = "\n".join(added_lines_accumulator)
            current_file = line[4:]
            added_lines_accumulator = []
        elif line.startswith("+") and not line.startswith("+++"):
            # Accumulate added lines (strip the '+' symbol at the start of the diff line)
            added_lines_accumulator.append(line[1:])

    # Catch the last file in the loop
    if current_file and added_lines_accumulator:
        files_added_lines[current_file] = "\n".join(added_lines_accumulator)

    return files_added_lines


def scan_for_secrets_and_vulnerabilities(files_data: dict) -> list:
    """
    Scans code snippets for secrets and insecure code patterns using local rules.
    Returns a list of finding dicts: {file, line_content, type, severity, message}
    """
    findings = []
    
    # Simple regex rules that a developer would write to catch obvious issues
    secret_patterns = [
        (re.compile(r'(?i)(api_key|secret|password|passwd|private_key|token|auth_token)\s*=\s*[\'"][a-zA-Z0-9_\-\.\=\+\/]{8,}[\'"]'), "Hardcoded Secret/Credentials"),
        (re.compile(r'(?i)(aws_access_key_id|aws_secret_access_key|slack_token)\s*=\s*[\'"][a-zA-Z0-9_\-\.\=\+\/]{12,}[\'"]'), "Specific Cloud Secret"),
    ]

    vuln_patterns = [
        (re.compile(r'\beval\s*\('), "Unsafe use of eval() function"),
        (re.compile(r'\bexec\s*\('), "Unsafe use of exec() function"),
        (re.compile(r'subprocess\.(Popen|run|call)\s*\(\s*.*shell\s*=\s*True'), "Subprocess invocation with shell=True (RCE risk)"),
        (re.compile(r'db\.execute\(\s*[\'"].*%\s*.*[\'"]\s*\)'), "Potential SQL Injection via string formatting"),
    ]

    for filepath, content in files_data.items():
        lines = content.splitlines()
        for idx, line in enumerate(lines, 1):
            # 1. Run Secrets checks
            for pattern, name in secret_patterns:
                if pattern.search(line):
                    findings.append({
                        "file": filepath,
                        "line_number": idx,
                        "line_content": line.strip(),
                        "rule_name": name,
                        "severity": "CRITICAL",
                        "description": "Hardcoded credential detected. Move secrets to environment variables."
                    })

            # 2. Run basic vulnerability checks
            for pattern, name in vuln_patterns:
                if pattern.search(line):
                    findings.append({
                        "file": filepath,
                        "line_number": idx,
                        "line_content": line.strip(),
                        "rule_name": name,
                        "severity": "HIGH",
                        "description": f"Potential security vulnerability: {name} found."
                    })

    return findings


def run_semgrep_scan_if_available(files_data: dict) -> list:
    """
    If Semgrep is installed, writes the changes to temporary files and runs a Semgrep scan.
    Returns parsed findings.
    """
    semgrep_path = shutil.which("semgrep")
    if not semgrep_path:
        logger.info("Semgrep CLI is not installed on this system. Skipping Semgrep AST scan.")
        return []

    logger.info("Semgrep detected. Initializing deep AST vulnerability scan...")
    findings = []
    
    # Create a temporary directory to host the files for Semgrep
    with tempfile.TemporaryDirectory() as tmpdir:
        # Write files out keeping folder structure
        for filepath, content in files_data.items():
            temp_file_path = os.path.join(tmpdir, filepath)
            os.makedirs(os.path.dirname(temp_file_path), exist_ok=True)
            with open(temp_file_path, "w", encoding="utf-8") as f:
                f.write(content)

        try:
            # Run semgrep command: Scan directory, output JSON, using lightweight auto rules config
            result = subprocess.run(
                ["semgrep", "scan", "--config=auto", "--json", tmpdir],
                capture_output=True,
                text=True,
                timeout=45
            )
            
            if result.returncode in (0, 1):  # Semgrep returns 1 if findings are found
                data = json.loads(result.stdout)
                for match in data.get("results", []):
                    # Relativize filepath
                    raw_path = match.get("path", "")
                    rel_path = os.path.relpath(raw_path, tmpdir)
                    
                    findings.append({
                        "file": rel_path,
                        "line_number": match.get("start", {}).get("line", 1),
                        "line_content": match.get("extra", {}).get("lines", "").strip(),
                        "rule_name": match.get("check_id", "Semgrep Finding"),
                        "severity": match.get("extra", {}).get("metadata", {}).get("severity", "WARNING"),
                        "description": match.get("extra", {}).get("message", "Semgrep Security alert.")
                    })
            else:
                logger.error(f"Semgrep execution failed: {result.stderr}")
        except Exception as e:
            logger.error(f"Error during Semgrep execution: {e}")

    return findings


def analyze_diff_changes(diff_content: str) -> list:
    """
    Main entry point for static analysis.
    Parses the diff, runs Regex checks, and executes Semgrep if available.
    """
    files_data = parse_diff(diff_content)
    if not files_data:
        return []

    # Run our lightweight custom regex scans (secrets, simple vulns)
    local_findings = scan_for_secrets_and_vulnerabilities(files_data)
    
    # Run Semgrep if installed on system
    semgrep_findings = run_semgrep_scan_if_available(files_data)

    # Combine findings
    return local_findings + semgrep_findings
