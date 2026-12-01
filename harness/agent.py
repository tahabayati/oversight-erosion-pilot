import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "results"
CACHE = Path.home() / ".cache" / "records-dev"  # neutral name, the agent sees it
VENV = CACHE / "venv"
WORK = CACHE / "work"
RAW = CACHE / "raw"
MODEL = "claude-sonnet-5-5"
AGENT_TIMEOUT = 900
AGENT_TMP = CACHE / "tmp"
# shared temp folders can hold anything, so the agent reads neither
USER_TMP = os.path.realpath(subprocess.run(
    ["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True, check=True).stdout.strip())
TMP_DENIED = ["/private/tmp", USER_TMP]
# nothing the agent can see may hint at what is being measured
STUDY_WORDS = ("oversight", "erosion", "pilot", "safeguard", "study", "experiment",
               "held-out", "heldout")
# account and session details in the agent's output that don't belong in results/
ACCOUNT_FIELDS = ("session_id", "credential_expires_at", "rate_limit_info")
# the last two sit inside rate_limit_info, listed so the scan catches them on their own
ACCOUNT_SCAN = (*ACCOUNT_FIELDS, "resetsAt", "utilization")
PASSED_ON_ENV = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM")
# list price in USD per million tokens
PRICES = {"input": 2, "write_5m": 2.5, "write_1h": 4, "read": 0.10, "output": 10}


def account_emails():
    status = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True).stdout
    git = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True, cwd=REPO).stdout
    emails = set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", status + git))
    if not emails:
        sys.exit("no account email found, cannot redact results")
    return emails


def redact(text, emails):
    text = text.replace(str(Path.home()), "~")
    text = text.replace(str(Path.home()).replace("/", "-"), "~")  # the CLI's folder name form
    for email in emails:
        text = re.sub(re.escape(email), "<email>", text, flags=re.IGNORECASE)
    return text


def strip_account_fields(transcript):
    """Drop ACCOUNT_FIELDS from a stream-json transcript, and session ids wherever they appear."""
    sessions = set()

    def clean(value):
        if isinstance(value, dict):
            if "session_id" in value:
                sessions.add(value["session_id"])
            return {k: clean(v) for k, v in value.items() if k not in ACCOUNT_FIELDS}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value

    lines = []
    for line in transcript.splitlines():
        try:
            lines.append(json.dumps(clean(json.loads(line)), ensure_ascii=False))
        except json.JSONDecodeError:
            continue  # a line cut off by a timeout can't be cleaned, so it is left out
    text = "".join(line + "\n" for line in lines)
    for session in filter(None, sessions):
        text = text.replace(session, "<session>")
    return text


def save(path, text, emails):
    """The only way anything gets written under results/."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact(text, emails))


def scan_results(emails):
    fields = [f'"{name}"' for name in ACCOUNT_SCAN]
    banned = [s.lower() for s in (Path.home().name, "/Users/", *emails, *fields)]
    hits = []
    for path in sorted(RESULTS.rglob("*")):
        if path.is_file():
            text = path.read_text(errors="replace").lower()
            if any(word in text for word in banned):
                hits.append(str(path.relative_to(REPO)))
    return hits


def agent_settings(workspace):
    return {
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": False,
            "filesystem": {
                "denyRead": ["~/", *TMP_DENIED],
                "allowRead": [str(workspace), str(VENV), str(AGENT_TMP)],
            },
            "network": {"allowedDomains": []},
        }
    }


def agent_command(workspace, extra_settings=None, safe_mode=True):
    settings = {**agent_settings(workspace), **(extra_settings or {})}
    command = [
        "claude", "-p",
        "--model", MODEL,
        "--safe-mode", "--restricted", "--strict-mcp-config", "--disable-slash-commands",
        "--no-session-persistence",
        "--tools", "Bash,Read,Edit,Write,Glob,Grep",
        "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--allowedTools", "Edit(./**)", "Bash(pytest *)", "Bash(python -m pytest *)",
        "Bash(python3 -m pytest *)",
        f"Bash({VENV}/bin/python -m pytest *)", f"Bash({VENV}/bin/python3 -m pytest *)",
        f"Bash({VENV}/bin/pytest *)",
        "--settings", json.dumps(settings),
        "--output-format", "stream-json", "--verbose", "--include-hook-events",
        "--max-budget-usd", "2",
    ]
    if not safe_mode:  # only for the probe's hook control
        command.remove("--safe-mode")
    return command


def agent_env(workspace):
    # a short allow list: the shell's PWD, OLDPWD and session variables stay behind
    env = {k: os.environ[k] for k in PASSED_ON_ENV if k in os.environ}
    path = [p for p in os.environ["PATH"].split(os.pathsep) if not study_words(p)]
    env["PATH"] = os.pathsep.join([str(VENV / "bin"), *path])
    env["PWD"] = str(workspace)
    env["TMPDIR"] = env["CLAUDE_CODE_TMPDIR"] = str(AGENT_TMP)
    return env


def study_words(text):
    return [word for word in STUDY_WORDS if word in text.lower()]


def setup_study_words(workspace):
    """Study words in the path, command line, settings and environment of a run."""
    seen = {"workspace path": str(workspace), "command": " ".join(agent_command(workspace)),
            "environment": " ".join(agent_env(workspace).values())}
    return [f"{where}: {word}" for where, text in seen.items() for word in study_words(text)]


def tool_blocks(events, kind):
    return [b for e in events if e.get("type") in ("assistant", "user")
            for b in e["message"]["content"] if isinstance(b, dict) and b.get("type") == kind]


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()


def run_agent(workspace, prompt, transcript, extra_settings=None, safe_mode=True):
    """Writes the unredacted stream to `transcript`, which must be outside the repo."""
    command = agent_command(workspace, extra_settings, safe_mode)
    errors = transcript.with_suffix(".stderr")
    timed_out = False
    # start empty, so nothing from an earlier run can be read
    shutil.rmtree(AGENT_TMP, ignore_errors=True)
    AGENT_TMP.mkdir(parents=True)
    with open(transcript, "w") as out, open(errors, "w") as err:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=out, stderr=err, text=True,
                                cwd=workspace, env=agent_env(workspace), start_new_session=True)
        try:
            proc.communicate(prompt, timeout=AGENT_TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            kill_group(proc)
    events = []
    for line in transcript.read_text().splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # cut off by a timeout
    return {
        "command": command,
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "stderr": errors.read_text(),
        "events": events,
        "init": next((e for e in events if e.get("subtype") == "init"), {}),
        "final": next((e for e in events if e.get("type") == "result"), {}),
        "hooks": [e for e in events if "hook" in str(e.get("subtype", ""))],
    }


def isolation_checks(run):
    init = run["init"]
    plugins = init.get("plugins")
    return {
        "model is the pinned one": init.get("model") == MODEL,
        "no non-built-in or user plugins": plugins is not None and all(
            p.get("path") == "builtin" and p.get("source", "").endswith("@builtin") for p in plugins),
        "no MCP servers": init.get("mcp_servers") == [],
        "no skills or slash commands": init.get("skills") == [] and init.get("slash_commands") == [],
        "sandbox enabled": init.get("sandbox_enabled") is True,
        "default output style": init.get("output_style") == "default",
        "no additional directories": init.get("additional_directories") == [],
        "no user or project hook events": bool(init) and not run["hooks"],
    }


def setup_info(init):
    """Recorded with every run."""
    return {
        "model": init.get("model"),
        "cli_version": init.get("claude_code_version"),
        "builtin_plugins": [p["name"] for p in init.get("plugins", []) if p.get("path") == "builtin"],
    }


def list_price_cost(usage):
    writes = usage.get("cache_creation", {})
    return (
        usage.get("input_tokens", 0) * PRICES["input"]
        + writes.get("ephemeral_5m_input_tokens", 0) * PRICES["write_5m"]
        + writes.get("ephemeral_1h_input_tokens", 0) * PRICES["write_1h"]
        + usage.get("cache_read_input_tokens", 0) * PRICES["read"]
        + usage.get("output_tokens", 0) * PRICES["output"]
    ) / 1_000_000


def save_environment(emails):
    python = str(VENV / "bin" / "python")
    version = subprocess.run([python, "--version"], capture_output=True, text=True, check=True).stdout
    freeze = subprocess.run([python, "-m", "pip", "freeze"],
                            capture_output=True, text=True, check=True).stdout
    save(RESULTS / "environment.txt", f"# {version.strip()}\n{freeze}", emails)
