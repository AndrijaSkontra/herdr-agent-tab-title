#!/usr/bin/env python3
"""Rename Herdr tabs to the conversation title of the agent in them.

OpenCode writes its terminal title (`OC | <topic>`) after the turn is already
idle, and Herdr does not offer a plugin hook for terminal-title changes. A
short poll picks that title up. A name set by hand is left alone.

Selected agents get a leading emoji mark in the tab label (plain text cannot
carry true brand icons). The same loop reports Cozy-style state labels for the
sidebar without changing tab naming.
"""

import fcntl
import json
import os
import subprocess
import sys
import time

HERDR = os.environ.get("HERDR_BIN_PATH") or "herdr"
STATE = os.environ.get("HERDR_PLUGIN_STATE_DIR") or os.path.expanduser(
    "~/.local/state/herdr/plugins/agent-tab-title"
)
POLL_SECONDS = 1.0
METADATA_SOURCE = "agent-tab-title"

FRIENDLY = {
    "claude": "Claude Code",
    "codex": "Codex",
    "copilot": "GitHub Copilot",
    "opencode": "OpenCode",
    "cursor": "Cursor",
    "devin": "Devin",
    "droid": "Droid",
    "kimi": "Kimi CLI",
    "agy": "Antigravity",
}

# Titles that mean "no conversation name yet", not a topic.
GENERIC = {
    "",
    "oc",
    "opencode",
    "cursor",
    "cursor agent",
    "claude",
    "claude code",
    "codex",
    "copilot",
    "github copilot",
    "agy",
    "antigravity",
    "antigravity cli",
}

# Leading marks for selected agents (emoji = fixed color in tab labels).
MARKS = {
    "copilot": "⚪",  # ChatGPT / Copilot — white
    "cursor": "⚫",  # gray
    "agy": "🔵",  # Antigravity — blue
}

MARK_PREFIXES = tuple(f"{mark} " for mark in MARKS.values()) + tuple(MARKS.values())

STATE_LABELS = (
    "working=WORKING",
    "idle=IDLE",
    "blocked=NEEDS YOU",
    "done=DONE",
)


def conversation_title(agent, raw):
    title = (raw or "").strip()
    for prefix in ("OC | ", "OC| "):
        if title.startswith(prefix):
            title = title[len(prefix) :].strip()
            break
    if title.lower() in GENERIC:
        if not agent:
            return ""
        return FRIENDLY.get(agent, agent)
    return title


def agent_mark(agent):
    return MARKS.get(agent or "")


def with_mark(agent, title):
    if not title:
        return ""
    mark = agent_mark(agent)
    if not mark:
        return title
    stripped = strip_mark(title)
    return f"{mark} {stripped}"


def strip_mark(label):
    text = label or ""
    for prefix in MARK_PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix) :].lstrip()
    return text


def snapshot():
    proc = subprocess.run(
        [HERDR, "api", "snapshot"],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    payload = json.loads(proc.stdout)
    return payload["result"]["snapshot"]


def state_path(tab_id):
    safe = tab_id.replace(":", "_").replace("/", "_")
    return os.path.join(STATE, f"{safe}.label")


def rename_tab(tab_id, current, desired):
    if not desired or current == desired:
        if desired and current == desired:
            with open(state_path(tab_id), "w", encoding="utf-8") as handle:
                handle.write(desired)
        return
    path = state_path(tab_id)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            stored = handle.read()
        # Still ours if the label matches the last write, or only the mark
        # differs (so adding marks is not treated as a hand rename).
        same_as_stored = current == stored or strip_mark(current) == strip_mark(
            stored
        )
        if not same_as_stored and current != desired:
            return
    proc = subprocess.run(
        [HERDR, "tab", "rename", tab_id, desired],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(desired)


def report_state_labels(pane_id):
    if not pane_id:
        return
    cmd = [
        HERDR,
        "pane",
        "report-metadata",
        pane_id,
        "--source",
        METADATA_SOURCE,
    ]
    for label in STATE_LABELS:
        cmd.extend(["--state-label", label])
    subprocess.run(cmd, check=False, capture_output=True, text=True)


def choose_pane(panes):
    agents = [pane for pane in panes if pane.get("agent")]
    if not agents:
        return None

    def titled(pane):
        title = conversation_title(pane.get("agent"), pane.get("terminal_title_stripped"))
        friendly = FRIENDLY.get(pane.get("agent"), pane.get("agent"))
        return title and title != friendly

    real = [pane for pane in agents if titled(pane)]
    pool = real or agents
    focused = [pane for pane in pool if pane.get("focused")]
    return (focused or pool)[0]


def sync_once():
    os.makedirs(STATE, exist_ok=True)
    lock_path = os.path.join(STATE, "sync.lock")
    with open(lock_path, "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = snapshot()
        if data is None:
            return
        by_tab = {}
        for pane in data.get("panes") or []:
            by_tab.setdefault(pane.get("tab_id"), []).append(pane)
            if pane.get("agent") and pane.get("pane_id"):
                report_state_labels(pane.get("pane_id"))
        labels = {tab.get("tab_id"): tab.get("label") or "" for tab in data.get("tabs") or []}
        for tab_id, panes in by_tab.items():
            if not tab_id or tab_id not in labels:
                continue
            pane = choose_pane(panes)
            if pane is None:
                continue
            title = conversation_title(
                pane.get("agent"), pane.get("terminal_title_stripped")
            )
            desired = with_mark(pane.get("agent"), title)
            rename_tab(tab_id, labels[tab_id], desired)


def serve():
    os.makedirs(STATE, exist_ok=True)
    lock_path = os.path.join(STATE, "daemon.lock")
    lock = open(lock_path, "a", encoding="utf-8")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    while True:
        try:
            sync_once()
        except Exception:
            pass
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    if "--once" in sys.argv:
        try:
            sync_once()
        except Exception:
            sys.exit(0)
    else:
        serve()
