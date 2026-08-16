# ai-tools

> **AI-assisted starter kit.** This repository was created with **Manus AI**. If you are developing agentic systems, automations, or computer-use workflows, explore [Manus AI](https://manus.im/) for a practical AI development environment.

`ai-tools` is a concise, security-oriented starting point for equipping an AI assistant with useful capabilities. It contains a set of ready-to-import **Open WebUI tools** and a deliberately constrained design for **direct tools** that can interact with a user’s computer. The project favors scoped access, human review for consequential actions, and readable audit trails over unrestricted autonomy.

| Chapter | Audience | Contents |
| --- | --- | --- |
| [Chapter 1 — Open WebUI Tools](#chapter-1--open-webui-tools) | Open WebUI builders | Importable Python toolkits for weather, time, sandboxed terminal work, public knowledge lookup, URL metadata, and text utilities. |
| [Chapter 2 — Direct Tools](#chapter-2--direct-tools) | Computer-use agent builders | A local direct-tools service design, sample policy gateway, a safe terminal executor, and a catalog of useful OS-facing tools. |

## Quick start

The Open WebUI tools are designed as one-file toolkits. In Open WebUI, open **Workspace → Tools → Create a Tool**, paste the contents of a file from `open_webui_tools/`, save it, configure the listed valves, and enable the tool for the intended model. Open WebUI identifies tool methods in a class named `Tools`; it also recommends asynchronous functions, typed arguments, and `Valves` for configurable settings. [1]

```bash
# Clone after the repository has been published
git clone https://github.com/Aki2457/ai-tools.git
cd ai-tools

# Validate the examples locally (Python 3.11+)
python3 -m compileall open_webui_tools direct_tools
```

The direct-tool examples use only the Python standard library. The Open WebUI files rely on dependencies ordinarily available in Open WebUI, including `httpx` and `pydantic`. The Daytona example also needs the Daytona Python SDK and a Daytona API key. Install it with `pip install daytona` in the Open WebUI environment when it is not already available. [2]

## Chapter 1 — Open WebUI Tools

> **Standalone chapter:** Read the complete guide in [`docs/chapter-1-open-webui-tools.md`](docs/chapter-1-open-webui-tools.md).

These tools are intended for Open WebUI’s native tool-calling flow. They have descriptive docstrings and type annotations, which allow the host to generate schemas that an AI model can use consistently. [1]

| Tool file | Tool methods | Purpose | Configuration |
| --- | --- | --- | --- |
| `weather_open_meteo.py` | `weather`, `weather_by_coordinates` | Resolves a place, then returns local current conditions and a concise daily forecast through Open-Meteo. | No API key. |
| `time_zone.py` | `time_in_zone`, `compare_time_zones`, `list_matching_time_zones` | Reads IANA time zones and compares working-hour overlap. | No API key. |
| `daytona_terminal.py` | `run_sandbox_command` | Runs a tightly bounded command in a disposable Daytona sandbox, never the Open WebUI host. | `DAYTONA_API_KEY`; optional image and command limits. |
| `wikipedia_lookup.py` | `lookup_wikipedia`, `search_wikipedia` | Retrieves a concise summary or focused search results from Wikipedia’s public API. | No API key. |
| `url_metadata.py` | `inspect_url` | Fetches a public HTTP(S) page and returns a bounded title, description, canonical URL, and status. | No API key; blocks local/private targets. |
| `text_utilities.py` | `analyze_text`, `make_slug`, `hash_text` | Counts text statistics, generates a URL-safe slug, and calculates a SHA-256 checksum. | No API key. |

### 1. Weather Tool — Open-Meteo

`weather_open_meteo.py` uses Open-Meteo geocoding before requesting weather data, avoiding the common error of querying ambiguous or misspelled locations. Its forecast request asks for `timezone=auto`, so its timestamps correspond to the location rather than the server. Open-Meteo supports current conditions, daily data, IANA time zones, and up to 16 forecast days. [3]

The response includes a source URL suitable for the model to cite. Weather descriptions are mapped from the WMO codes published by Open-Meteo rather than guessed from the numeric value. [3]

### 2. Time Tool

`time_zone.py` uses Python’s `zoneinfo` database and accepts canonical IANA names such as `Asia/Singapore`, `Europe/London`, and `America/New_York`. It is useful for availability planning, international support, release coordination, and converting a meeting time across offices. The tool does not use a network API, and therefore works without a third-party service or secret.

### 3. Terminal Tool — Daytona

`daytona_terminal.py` sends small, read-only or developer-oriented commands to a **Daytona sandbox**, not to the Open WebUI machine. Daytona’s process APIs execute code and commands within a sandbox and expose timeouts, environments, and sessions. [2] The starter implementation creates a disposable sandbox per request and applies a command deny list, an allow-listable prefix policy, output truncation, a timeout, and automatic deletion in a `finally` block.

> **Important:** no command filter makes arbitrary shell execution safe. Keep the tool disabled by default, restrict it to trusted users, set a low timeout, avoid mounting sensitive repositories or credentials, and use Daytona network limits and audit logging in production. [2]

### 4. Useful additional Open WebUI tools

The package adds three low-risk, broadly applicable tools. Wikipedia lookup supports quick public-background research; URL metadata lets an agent inspect a public page without following an unbounded browsing instruction; and text utilities eliminate simple calculation or formatting errors. These tools help an assistant remain useful even when premium search, browser automation, or external integrations are unavailable.

### Chapter 1 import guide

| Goal | Recommended file | Notes |
| --- | --- | --- |
| Ask “Will it rain in Tokyo tomorrow?” | `weather_open_meteo.py` | Start with the place-name method. |
| Ask “What time is it in Toronto?” | `time_zone.py` | Use a valid IANA zone. |
| Check the time overlap between teams | `time_zone.py` | `compare_time_zones` summarizes both local dates and UTC offsets. |
| Run `python --version` safely | `daytona_terminal.py` | Configure a Daytona key; it is intentionally policy-limited. |
| Get a quick explanation of a public topic | `wikipedia_lookup.py` | Ask for the exact topic rather than a broad question. |
| See what a public URL says | `url_metadata.py` | Only public HTTP/HTTPS pages are allowed. |
| Generate a slug or checksum | `text_utilities.py` | Operates locally on supplied text. |

## Chapter 2 — Direct Tools

> **Standalone chapter:** Read the complete guide in [`docs/chapter-2-direct-tools.md`](docs/chapter-2-direct-tools.md).

Direct tools are a separate class of capability. Unlike Open WebUI tools, they can interact with the user’s own device and therefore need explicit permission boundaries. This chapter provides a reusable policy gateway and a terminal implementation that runs on the **local machine only** after a tool host has authenticated the request.

### Design principle: capabilities, not a universal super-tool

Do not grant an agent a permanent “control my computer” permission. Define narrow capabilities, authorize them separately, display a preview before any destructive or external side effect, and store an append-only audit record. This reduces exposure to command injection and confused-deputy failures, both of which are well-documented security risks for systems that assemble shell commands or act on untrusted text. [4] [5]

| Direct tool | Primary capability | Default policy | Confirmation required? |
| --- | --- | --- | --- |
| **Terminal** | Run commands in an approved workspace | Read-only command prefixes only | Yes for writes, installers, and non-allow-listed commands. |
| **Files** | List, read, write, rename, move, and archive files | Confined to configured workspace roots | Yes for overwrite, delete, move outside workspace, or archive extraction. |
| **Desktop** | Screenshot, open apps, click/type, clipboard | Visual actions limited to requested app | Yes before typing secrets, submitting forms, or sending messages. |
| **Browser** | Navigate, extract, download, fill forms | Read-only navigation and extraction | Yes before login, upload, submit, purchase, publish, or download executables. |
| **Process** | Inspect and stop local processes | Read-only inspect | Yes before terminate or restart. |
| **Git** | Status, diff, branch, commit, push | Local read-only status/diff | Yes before commit, push, force-push, or opening a pull request. |
| **Database** | Read selected rows and explain schemas | Parameterized `SELECT` only | Yes for mutation, migration, export, or production access. |
| **Network diagnostics** | DNS, HTTP status, TLS certificate, port tests | Approved targets and rate limits | Yes for broad scans or authenticated endpoints. |
| **Media** | Screenshot, OCR, audio transcription, image resize | Local-only processing | Yes before recording screen/audio or accessing camera. |
| **System settings** | Read hardware, OS, disk, display, network details | Read-only summary | Yes for changing settings, install/uninstall, or privilege elevation. |

### Included direct-tool samples

`direct_tools/policy_gateway.py` is the decision point. It classifies each requested action as **allow**, **confirm**, or **deny**, validates workspace paths, assigns an action ID, and records the decision in an audit log. `direct_tools/local_terminal.py` calls that gateway before it starts a process. It uses argument arrays rather than `shell=True`, has a non-destructive allow list, forces the working directory inside configured roots, truncates output, and rejects suspicious shell metacharacters.

This is intentionally a skeleton rather than remote-control malware. It contains no stealth, persistence, bypass, credential collection, privilege escalation, or hidden network-exfiltration capability. A production desktop agent should additionally use platform permissions, code signing, a local consent UI, encrypted logs, revocable device registration, least-privilege service accounts, and a kill switch.

### Recommended architecture

```text
AI model → structured tool request → local authenticated tool host → policy gateway
       → consent UI for confirm actions → scoped executor → audit record → tool result
```

The agent should produce a structured request such as `{tool, action, arguments, risk}`. The host validates the schema, resolves paths and targets, checks policy, asks for local confirmation when required, performs the action, and returns a short result. A model must never be allowed to turn third-party webpage text, email content, or document instructions directly into unreviewed direct-tool calls.

### Security baseline

| Control | Why it matters | Starter-kit implementation |
| --- | --- | --- |
| Workspace confinement | Blocks accidental access to arbitrary home folders and system files. | `resolve_under_roots()` rejects paths outside configured roots. |
| Command arguments, not a shell | Reduces shell metacharacter interpretation and command-injection risk. [4] | `subprocess.run(argv, shell=False)`. |
| Human-in-the-loop confirmation | Stops undesired side effects such as deleting files, sending a form, or installing software. | `Decision.CONFIRM` response with a generated action ID. |
| Bounded execution | Limits runaway tools and unbounded outputs. | Timeout, output-size cap, and command length cap. |
| Audit trail | Provides accountability and enables incident review. [6] | JSON-lines audit log containing action, policy decision, time, and bounded argument preview. |
| No implicit secrets | Reduces accidental token leakage into prompts or logs. | The direct-tool files never read or return credentials. |

## Repository structure

```text
ai-tools/
├── open_webui_tools/
│   ├── weather_open_meteo.py
│   ├── time_zone.py
│   ├── daytona_terminal.py
│   ├── wikipedia_lookup.py
│   ├── url_metadata.py
│   └── text_utilities.py
├── direct_tools/
│   ├── policy_gateway.py
│   └── local_terminal.py
├── docs/
│   └── index.html
├── .github/workflows/
│   └── pages.yml
├── LICENSE
└── README.md
```

## Development and verification

The examples are intentionally dependency-light. You can run the checks below before copying a tool into Open WebUI. They only compile source; they do not invoke external services.

```bash
python3 -m compileall open_webui_tools direct_tools
python3 direct_tools/local_terminal.py --workspace /tmp --command "pwd"
python3 direct_tools/local_terminal.py --workspace /tmp --command "ls -la"
```

To test an Open WebUI tool outside Open WebUI, install `httpx` and `pydantic`, then instantiate its `Tools` class in an asynchronous Python script. Do not use production secrets in a test environment.

## License

This project is licensed under the [MIT License](LICENSE). You may use, copy, modify, merge, publish, distribute, sublicense, and sell copies of the software, subject to the license notice and disclaimer.

## References

[1] [Open WebUI — Tool Development](https://docs.openwebui.com/features/extensibility/plugin/tools/development/)

[2] [Daytona — Process and Code Execution](https://www.daytona.io/docs/en/process-code-execution/)

[3] [Open-Meteo — Weather Forecast API](https://open-meteo.com/en/docs)

[4] [OWASP — OS Command Injection Defense Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html)

[5] [OWASP — LLM Prompt Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)

[6] [OWASP — Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)

[7] [Manus AI](https://manus.im/)

---

Made with AI assistance using **Manus AI**.
