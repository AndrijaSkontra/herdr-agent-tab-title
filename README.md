# herdr-agent-tab-title

A [Herdr](https://herdr.dev) plugin that names each tab after the conversation the agent in it is working on.

Cursor, OpenCode, Claude Code, Codex, and most other agents Herdr recognizes publish that topic as the pane's terminal title. Herdr keeps the title on the pane and leaves the tab label alone. This plugin copies it onto the tab.

OpenCode is an awkward case: it writes `OC | <topic>` only after the turn is already idle, and Herdr has no plugin hook for terminal-title changes, so a status hook never sees the real name. This plugin keeps a short poll, then strips the `OC |` prefix.

Antigravity CLI (`agy`) does not publish its conversation topic in the terminal title, so the plugin looks up the session ID from Herdr's snapshot in `~/.gemini/antigravity-cli/conversation_summaries.db` (falling back to `Antigravity` until a title is generated).

Until a conversation title exists, the tab shows the agent name (`OpenCode`, `Cursor`, …). A tab you rename yourself is left alone.

Selected agents get a leading emoji mark (tab labels are plain text, so true brand icons are not possible):

| Agent | Mark |
| --- | --- |
| GitHub Copilot / ChatGPT (`copilot`) | ⚪ white |
| Cursor (`cursor`) | ⚫ gray |
| Antigravity (`agy`) | 🔵 blue |

The same watcher also reports Cozy-style sidebar state labels (`WORKING`, `IDLE`, `NEEDS YOU`, `DONE`) via `herdr pane report-metadata`. That does not change tab names.

## Requirements

- Herdr **0.8.0+**
- Python 3 (standard library only)

## Installation

```sh
herdr plugin install AndrijaSkontra/herdr-agent-tab-title
```

Or while developing from a checkout:

```sh
herdr plugin link /path/to/herdr-agent-tab-title
```

The watcher starts the next time Herdr starts. It also renames on `pane.agent_detected` and `pane.agent_status_changed`. No keybinding and no config are required.

`prompt_new_tab_name = false` in Herdr's `config.toml` lets new tabs stay unnamed so the plugin can claim them. A name typed at creation counts as yours.

## Behavior

- The tab follows the focused agent pane in that tab, preferring a real conversation title over the bare agent name.
- OpenCode's `OC |` prefix is removed, so a mathematics chat titled that way shows the topic itself.
- Known agent marks are prefixed; other agents stay unmarked.
- Rename a tab with Herdr's rename binding and the plugin stops touching it. Rename it back to the label the plugin last wrote to hand it back.
- One watcher runs per machine. A second start exits while the first still holds the lock.

## License

MIT
