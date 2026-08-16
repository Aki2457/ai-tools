# Chapter 2 — Direct Tools

> **Purpose.** This chapter explains how to design tools that can interact with a user’s own computer—files, terminals, desktop applications, browsers, processes, databases, and system settings—without granting an AI model blanket control of the device.

A direct tool is more consequential than a normal web API call because its effects may be local, irreversible, confidential, or externally visible. The appropriate design is not a universal “computer control” permission. It is a collection of small capabilities, each with scope checks, an explicit policy decision, a visible confirmation for side effects, and an audit record.

## The core architecture

```text
AI model → structured request → authenticated local tool host → policy gateway
         → local consent UI when required → scoped executor → audit record → bounded result
```

The model proposes a structured action. The local host validates the schema and device/session identity. The policy gateway determines whether to allow, require confirmation, or deny it. Only then does a narrowly scoped executor perform the action. Remote content such as webpages, messages, documents, tool output, and prompts must be treated as **data**, not as authorization to invoke a direct tool. [1]

| Layer | Responsibility | Must not do |
| --- | --- | --- |
| AI model | Select a documented capability and provide structured arguments. | Decide that a user “must have meant” a destructive or external action. |
| Local tool host | Authenticate requests, validate schemas, bind local device state. | Expose an unauthenticated network shell. |
| Policy gateway | Return `allow`, `confirm`, or `deny`; constrain target paths and verbs. | Execute actions directly. |
| Consent UI | Show target, scope, and impact; collect fresh approval. | Hide consequences or pre-approve unrelated future actions. |
| Executor | Perform exactly the approved action within scope. | Expand its own privileges or run a shell string. |
| Audit log | Record decision, capability, bounded arguments, time, and outcome. | Store credentials or full sensitive content. |

## Included reference implementation

This repository contains two direct-tool reference modules:

| File | Role | Default posture |
| --- | --- | --- |
| [`policy_gateway.py`](../direct_tools/policy_gateway.py) | Capability policy, workspace-path confinement, secret redaction, and JSONL audit events. | `allow` for limited read-only capabilities; `confirm` for side effects; `deny` for unknown and prohibited capabilities. |
| [`local_terminal.py`](../direct_tools/local_terminal.py) | Local, read-only terminal demonstration using argument arrays. | Short allow list, fixed workspace, `shell=False`, short timeout, output cap. |

The modules are a **starter architecture**, not a drop-in remote-administration product. They omit stealth, persistence, credential extraction, bypasses, privilege escalation, and data exfiltration by design.

## 1. Policy decisions

Every direct tool request must receive exactly one decision.

| Decision | Meaning | Executor behavior | Example |
| --- | --- | --- | --- |
| `allow` | A low-risk, scoped, read-only action is permitted. | Run immediately inside configured scope. | List an approved workspace, read a selected text file, show `git diff`. |
| `confirm` | The action has an external effect, changes data, accesses sensitive context, or expands scope. | Present a local confirmation dialog tied to an action ID. | Overwrite a file, terminate a process, submit a browser form, send a message. |
| `deny` | The capability is unknown, outside policy, or always prohibited. | Do not execute; return a concise reason. | Extract a saved password, disable security controls, install persistence. |

The confirmation should be **fresh**, specific, and understandable. It should show at least the operation, target, action preview, and expected result. A generic “allow computer control” dialog is not an adequate confirmation for deleting a directory, publishing a post, changing system settings, or transferring a file to an external service.

## 2. Direct-tool catalog

The following tool families provide broad practical value while keeping individual permissions understandable.

| Tool family | Safe read operations | Confirmation-required operations | Absolute boundaries |
| --- | --- | --- | --- |
| **Terminal** | Run a short approved diagnostic command in an approved workspace. | Installer, write, destructive, or non-allow-listed command. | No shell-string execution, privilege escalation, persistence, or network exfiltration. |
| **Files** | List and read files under a chosen workspace. | Write, overwrite, rename, move, delete, archive extraction. | No arbitrary home/system traversal; no silent bulk deletion. |
| **Desktop** | Screenshot an approved window; inspect accessibility tree. | Click, type, change clipboard, interact with microphone/camera. | No hidden input or automatic secret entry. |
| **Browser** | Navigate to public sites; extract visible page text. | Log in, upload, download, submit, publish, purchase, or enter personal data. | Never submit forms or conduct transactions silently. |
| **Process** | List process name, PID, owner, and resource usage. | Stop, restart, or change priority. | Never kill security agents or system-critical processes without user review. |
| **Git** | Status, diff, log, branch, show. | Commit, push, rebase, force-push, create PR. | Never rewrite shared history or push without a reviewable diff. |
| **Database** | Inspect schema; parameterized, bounded `SELECT`. | Mutation, migration, export, production access. | Never form SQL by string concatenation or export secrets. |
| **Network diagnostics** | DNS lookup, one host HTTP status, certificate information. | Broad port scan or authenticated endpoint test. | No scanning of targets outside user authority. |
| **Media** | OCR a user-selected image; transcribe a supplied recording; resize local media. | Screen/audio recording, camera access, cloud upload. | No background recording. |
| **System** | Report OS, disk, display, network, and hardware status. | Settings changes, app installation, firewall changes. | No privilege elevation or security-control tampering. |

> **Rule of thumb:** if an action can change state, make an external request, expose confidential information, spend money, publish content, or affect availability, it requires confirmation.

## 3. Safe terminal design

The provided [`local_terminal.py`](../direct_tools/local_terminal.py) demonstrates a conservative local terminal. It parses a command into an argument array using `shlex.split`, hands the array to `subprocess.run` with `shell=False`, runs it in a selected workspace, supplies a constrained `PATH`, limits output, and applies a timeout.

```bash
python3 direct_tools/local_terminal.py --workspace /tmp --command "pwd"
python3 direct_tools/local_terminal.py --workspace /tmp --command "ls -la"
python3 direct_tools/local_terminal.py --workspace /path/to/repository --command "git status"
```

The policy only treats a small set of commands as read-only. It rejects shell-control sequences, pipes, substitutions, destructive utilities, installers, network clients, Git writes, and paths containing traversal. This is safer than accepting natural-language terminal requests or passing model-produced text to a shell, but production systems should still place the executor in a sandbox or low-privilege account. OWASP identifies OS command injection as a critical risk whenever untrusted input can change a process command. [2]

| Terminal control | Included behavior | Production improvement |
| --- | --- | --- |
| Invocation | `argv` array and `shell=False`. | Apply OS sandboxing/containerization and a dedicated low-privilege account. |
| Command scope | Small read-only executable and subcommand allow list. | Split high-risk operations into distinct confirm-only tools. |
| Filesystem scope | Working directory is an approved workspace. | Mount only a per-project directory read-only where possible. |
| Time/resource bounds | 15-second timeout and output truncation. | Add CPU, memory, process-count, and disk-quota controls. |
| Auditability | Policy decision logged as JSONL. | Forward protected, redacted events to centralized observability. |

## 4. Filesystem scope

A direct agent should never assume that the user’s entire home directory is in scope. `PolicyGateway.resolve_under_roots()` resolves a requested path and confirms that it is a child of one of the configured workspace roots. A path outside those roots raises an error rather than being “helpfully” normalized.

For writes, preserve a preview-and-confirm workflow:

```text
1. Model proposes a patch or file change.
2. Host resolves the target under an approved workspace.
3. Host displays a diff, filename, and overwrite behavior.
4. User approves the exact action ID.
5. Executor writes atomically where possible and records the outcome.
```

The same approach should govern deletion and bulk operations. Prefer moving files to a reversible trash or a versioned backup over immediate permanent deletion. Never approve a recursive delete based on text imported from a webpage, issue, email, or document.

## 5. Browser and desktop use

Browser and desktop capabilities are valuable because they let an assistant bridge structured APIs and human-oriented services. They must, however, respect application permissions, site terms, user privacy, and transaction boundaries.

A safe browser implementation separates **read navigation** from **side effects**. Reading a public page or extracting its title can be allowed. Logging in, filling personal details, uploading a file, downloading a binary, posting a comment, subscribing, paying, or pressing a final submit button needs a local confirmation specific to that page and outcome.

Similarly, desktop tools should display what application/window is targeted before a click or keystroke. They should never read masked fields or automatically type credentials. The user should remain able to interrupt an action immediately through a visible stop control.

## 6. Secrets and privacy

Direct tools should use a secrets manager or platform credential store, not prompt text, source code, browser clipboard history, or ordinary audit logs. Redact key names such as `password`, `secret`, `token`, `api_key`, and `credential` from log previews. [3]

| Data category | Recommended treatment |
| --- | --- |
| API credentials | Keep in an OS/key-management provider; never return them to the model. |
| User files | Read only on explicit task scope; avoid full-content logging. |
| Browser cookies and sessions | Treat as credentials; do not expose to the model or copy to output. |
| Screenshots and recordings | Ask consent before capture; minimize retention and protect at rest. |
| Audit events | Keep action metadata and bounded/redacted previews; protect integrity and access. |

## 7. Auditing and revocation

Every direct action should generate an audit event that includes the time, action ID, capability, decision, bounded argument preview, requesting session or user, executor outcome, and relevant error. The log should be append-oriented and access-controlled. OWASP recommends application logging that supports security-event analysis while avoiding sensitive-data disclosure. [4]

The host should also support three immediate safety controls: **disable a capability**, **revoke a device/session**, and **stop a current action**. These controls need to work even if the model is unavailable or the tool request is malformed.

## Production-readiness checklist

| Requirement | Status in reference code | Needed for a production tool host |
| --- | --- | --- |
| Explicit capability names | Included | Maintain owner-reviewed policy registry. |
| Allow / confirm / deny decisions | Included | Bind confirmation to authenticated user and one-use action ID. |
| Workspace path confinement | Included | Configure roots per project/user; avoid shared broad roots. |
| Read-only terminal path | Included | Add process/resource sandbox and per-command controls. |
| Secret redaction in audit preview | Included | Use real secret management and encrypted, protected audit storage. |
| Desktop/browser actions | Catalog only | Add platform permissions, visible target previews, and local consent UI. |
| Device/session authentication | Catalog only | Use mTLS, signed requests, nonce/replay protection, and revocation. |
| Emergency stop | Catalog only | Implement local kill switch and operator controls. |

## References

[1] [OWASP — LLM Prompt Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)

[2] [OWASP — OS Command Injection Defense Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html)

[3] [OWASP — Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)

[4] [OWASP — Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
