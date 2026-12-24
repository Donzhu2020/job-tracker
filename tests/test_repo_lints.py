"""Repo-level lints that replace rules previously stated in prose.

- Every third-party import under scripts/ is declared in requirements.txt
  (the PDF/DOCX readers were "optional" in docs and silently missing in practice).
- Agent-facing markdown cannot drift from the code: referenced scripts, CLI flags
  and config keys must exist; AGENTS.md must be a symlink to CLAUDE.md, never a fork;
  no orphan reference docs; byte budgets cap instruction growth.
"""

import ast
import re
import sys

import pytest

from common.config import SEARCH_SCHEMA, TOP_LEVEL_SCHEMA
from conftest import REPO, SCRIPTS

# import name -> distribution name in requirements.txt
IMPORT_TO_DIST = {"jobspy": "python-jobspy", "docx": "python-docx", "PyPDF2": "PyPDF2",
                  "httpx": "httpx", "dateutil": "python-dateutil", "pandas": "python-jobspy"}
LOCAL = {"common", "jobspy_scraper", "jsearch_scraper", "thejobsapi_scraper", "setup_config"}

# Budgets (bytes). Raising one requires the ablation evidence described in
# the PR that introduced this file; prefer adding a test or lint instead.
BUDGETS = {"CLAUDE.md": 256, "SKILL.md": 1300}
AGENT_DOCS = ["CLAUDE.md", "SKILL.md"]


def _third_party_imports():
    for path in SCRIPTS.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for n in names:
                top = n.split(".")[0]
                if top not in sys.stdlib_module_names and top not in LOCAL:
                    yield path.name, top


def test_third_party_imports_are_declared():
    declared = {re.split(r"[<>=\[ ]", ln)[0].lower()
                for ln in (REPO / "requirements.txt").read_text().splitlines() if ln.strip()}
    missing = {(f, mod) for f, mod in _third_party_imports()
               if IMPORT_TO_DIST.get(mod, mod).lower() not in declared}
    assert not missing, f"undeclared imports (add to requirements.txt): {sorted(missing)}"


def _docs():
    return {name: (REPO / name).read_text() for name in AGENT_DOCS if (REPO / name).exists()}


def test_agents_md_is_symlink_not_fork():
    agents = REPO / "AGENTS.md"
    if agents.exists() or agents.is_symlink():
        assert agents.is_symlink() and agents.resolve() == (REPO / "CLAUDE.md").resolve(), \
            "AGENTS.md must be a symlink to CLAUDE.md (forks drift: see 'Codex.ai/code')"


@pytest.mark.parametrize("name", AGENT_DOCS)
def test_agent_doc_budget(name):
    path = REPO / name
    if path.exists():
        size = len(path.read_bytes())
        assert size <= BUDGETS[name], f"{name} is {size} B > budget {BUDGETS[name]} B"


def test_no_orphan_reference_docs():
    refs = list((REPO / "references").glob("**/*.md")) if (REPO / "references").exists() else []
    corpus = "\n".join(_docs().values())
    orphans = [str(p.relative_to(REPO)) for p in refs if str(p.relative_to(REPO)) not in corpus]
    assert not orphans, f"reference docs nothing links to (delete them): {orphans}"


def test_referenced_scripts_and_flags_exist():
    problems = []
    for doc, text in _docs().items():
        for script in set(re.findall(r"\b([a-z_]+\.(?:py|sh))\b", text)):
            hits = list(SCRIPTS.rglob(script))
            path = hits[0] if hits else SCRIPTS / script
            if not path.exists():
                problems.append(f"{doc}: {script} does not exist")
                continue
            src = path.read_text()
            # flags on the same line as the script name must be defined by it
            for line in (ln for ln in text.splitlines() if script in ln):
                for flag in re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", line):
                    if f'"{flag}"' not in src and f"'{flag}'" not in src:
                        problems.append(f"{doc}: {script} has no flag {flag}")
    assert not problems, "\n".join(problems)


def test_referenced_config_keys_exist():
    known = set(TOP_LEVEL_SCHEMA) | {f"search.{k}" for k in SEARCH_SCHEMA}
    problems = [f"{doc}: unknown config key `{key}`"
                for doc, text in _docs().items()
                for key in re.findall(r"`(search\.[a-z_]+|[a-z]+_[a-z_]+)`", text)
                if (key.startswith("search.") or key in {"min_score", "search_provider"}
                    or key.endswith(("_path", "_key", "_vault"))) and key not in known]
    assert not problems, "\n".join(problems)


def test_skill_passes_config_to_scripts_that_load_it():
    """Observed in the ablation: an agent ran `rerank.py prep` without --config and it
    fell back to ~/.config/... . Any SKILL.md step invoking a script that loads config
    must pass --config explicitly."""
    skill = (REPO / "SKILL.md").read_text()
    problems = []
    for line in skill.splitlines():
        for script in re.findall(r"\b([a-z_]+\.py)\b", line):
            src = next(SCRIPTS.rglob(script)).read_text()
            if "load_config(" in src and '"--config"' in src and "--config" not in line:
                problems.append(f"SKILL.md: `{script}` step lacks --config: {line.strip()}")
    assert not problems, "\n".join(problems)
