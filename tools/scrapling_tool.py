#!/usr/bin/env python3
"""
Scrapling extraction tool for Hermes.

Uses the Scrapling CLI to fetch and optionally select content from a URL.
This avoids requiring Firecrawl for basic extraction workflows.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


_DEFAULT_SCRAPLING_BIN = str(Path.home() / ".local" / "share" / "scrapling-venv" / "bin" / "scrapling")


def _resolve_scrapling_bin() -> str | None:
    """Return an executable scrapling binary path, preferring explicit env."""
    env_bin = os.getenv("SCRAPLING_BIN", "").strip()
    if env_bin:
        return env_bin if os.path.exists(env_bin) else None
    which_bin = shutil.which("scrapling")
    if which_bin:
        return which_bin
    if os.path.exists(_DEFAULT_SCRAPLING_BIN):
        return _DEFAULT_SCRAPLING_BIN
    return None


def check_scrapling_available() -> bool:
    """Check whether Scrapling CLI is available."""
    return _resolve_scrapling_bin() is not None


def scrapling_extract_tool(
    url: str,
    css_selector: str | None = None,
    output_format: str = "markdown",
    timeout: int = 30,
    impersonate: str = "chrome,firefox,safari",
    verify_ssl: bool = True,
) -> str:
    """
    Extract content from a URL using Scrapling CLI.

    Args:
        url: Target URL (http/https).
        css_selector: Optional CSS selector for focused extraction.
        output_format: markdown|html|text
        timeout: Network timeout in seconds.
        impersonate: Browser impersonation profile(s) for curl_cffi backend.
    """
    if not url or not isinstance(url, str):
        return json.dumps({"error": "url is required"}, ensure_ascii=False)

    if not url.startswith(("http://", "https://")):
        return json.dumps({"error": "url must start with http:// or https://"}, ensure_ascii=False)

    if output_format not in {"markdown", "html", "text"}:
        return json.dumps({"error": "output_format must be one of: markdown, html, text"}, ensure_ascii=False)

    if timeout < 1:
        timeout = 1
    if timeout > 120:
        timeout = 120

    scrapling_bin = _resolve_scrapling_bin()
    if not scrapling_bin:
        return json.dumps(
            {
                "error": "Scrapling CLI not found. Install it and/or set SCRAPLING_BIN."
            },
            ensure_ascii=False,
        )

    suffix = ".md" if output_format == "markdown" else ".html" if output_format == "html" else ".txt"

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="hermes_scrapling_", suffix=suffix, delete=False) as tmp:
            tmp_path = tmp.name

        cmd = [
            scrapling_bin,
            "extract",
            "get",
            url,
            tmp_path,
            "--timeout",
            str(timeout),
            "--impersonate",
            impersonate,
            "--stealthy-headers",
        ]
        if not verify_ssl:
            cmd.append("--no-verify")
        if css_selector:
            cmd.extend(["--css-selector", css_selector])

        def _run(command: list[str]) -> subprocess.CompletedProcess:
            return subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout + 30,
            )

        completed = _run(cmd)

        # Some environments have broken CA roots; retry once with --no-verify.
        cert_error = "certificate problem" in ((completed.stderr or completed.stdout or "").lower())
        if completed.returncode != 0 and cert_error and verify_ssl:
            retry_cmd = cmd + ["--no-verify"]
            completed = _run(retry_cmd)

        if completed.returncode != 0:
            err = (completed.stderr or completed.stdout or "").strip()
            return json.dumps(
                {"success": False, "error": f"scrapling failed: {err[:1000]}"},
                ensure_ascii=False,
            )

        content = Path(tmp_path).read_text(encoding="utf-8", errors="replace")
        original_len = len(content)
        max_len = 200_000
        truncated = False
        if original_len > max_len:
            content = content[:max_len]
            truncated = True

        return json.dumps(
            {
                "success": True,
                "url": url,
                "selector": css_selector,
                "format": output_format,
                "content": content,
                "content_length": original_len,
                "truncated": truncated,
            },
            ensure_ascii=False,
        )
    except subprocess.TimeoutExpired:
        return json.dumps(
            {"success": False, "error": "scrapling command timed out"},
            ensure_ascii=False,
        )
    except Exception as exc:
        return json.dumps(
            {"success": False, "error": f"scrapling extraction failed: {exc}"},
            ensure_ascii=False,
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


SCRAPLING_EXTRACT_SCHEMA = {
    "name": "scrapling_extract",
    "description": "Extract webpage content with Scrapling. Supports optional CSS selector targeting and markdown/html/text outputs.",
    "parameters": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The full URL to fetch (must start with http:// or https://).",
            },
            "css_selector": {
                "type": "string",
                "description": "Optional CSS selector to extract only specific elements.",
            },
            "output_format": {
                "type": "string",
                "enum": ["markdown", "html", "text"],
                "description": "Output format for extracted content.",
            },
            "timeout": {
                "type": "integer",
                "description": "Request timeout in seconds (1-120).",
            },
            "impersonate": {
                "type": "string",
                "description": "Browser profile(s), e.g. 'chrome' or 'chrome,firefox,safari'.",
            },
            "verify_ssl": {
                "type": "boolean",
                "description": "Whether to verify TLS certificates (default true).",
            },
        },
        "required": ["url"],
    },
}


from tools.registry import registry

registry.register(
    name="scrapling_extract",
    toolset="web",
    schema=SCRAPLING_EXTRACT_SCHEMA,
    handler=lambda args, **kw: scrapling_extract_tool(
        url=args.get("url", ""),
        css_selector=args.get("css_selector"),
        output_format=args.get("output_format", "markdown"),
        timeout=args.get("timeout", 30),
        impersonate=args.get("impersonate", "chrome,firefox,safari"),
        verify_ssl=args.get("verify_ssl", True),
    ),
    check_fn=check_scrapling_available,
)
