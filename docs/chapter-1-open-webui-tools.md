# Chapter 1 — Open WebUI Tools

> **Purpose.** This chapter explains the importable toolkits in `open_webui_tools/`. It is written for administrators who want to give an Open WebUI model practical, well-scoped capabilities without adding opaque third-party code.

Open WebUI custom toolkits are self-contained Python files that expose a class named `Tools`. Their typed methods generate tool schemas for models, and configuration can be exposed with administrator-managed `Valves`. Open WebUI recommends asynchronous tool methods for future compatibility. [1]

| Toolkit | Main methods | External dependency | Intended use |
| --- | --- | --- | --- |
| [`weather_open_meteo.py`](../open_webui_tools/weather_open_meteo.py) | `weather`, `weather_by_coordinates` | Open-Meteo public API | Current conditions and concise forecasts. |
| [`time_zone.py`](../open_webui_tools/time_zone.py) | `time_in_zone`, `compare_time_zones`, `list_matching_time_zones` | Python standard library | Local time conversion and team-overlap checks. |
| [`daytona_terminal.py`](../open_webui_tools/daytona_terminal.py) | `run_sandbox_command` | Daytona SDK and credentials | Low-risk developer inspection commands in a disposable sandbox. |
| [`wikipedia_lookup.py`](../open_webui_tools/wikipedia_lookup.py) | `lookup_wikipedia`, `search_wikipedia` | Wikipedia public API | Brief public-background research with article links. |
| [`url_metadata.py`](../open_webui_tools/url_metadata.py) | `inspect_url` | Public HTTP(S) | Bounded title, description, canonical URL, and preview inspection. |
| [`text_utilities.py`](../open_webui_tools/text_utilities.py) | `analyze_text`, `make_slug`, `hash_text` | None | Local deterministic formatting and analysis. |

## Installation

Create a new workspace tool in Open WebUI, paste the contents of **one** Python file from `open_webui_tools/`, save it, and configure any required valves. Tools should be reviewed before import because Open WebUI workspace tools execute Python code on the server. Restrict tool creation and import privileges to trusted administrators. [1]

```text
Workspace → Tools → Create a Tool → paste one toolkit → Save → configure Valves → Enable for the required model
```

> **Deployment principle:** Enable tools one at a time. Test a normal success case, a malformed input case, and a service-outage case before making a tool broadly available.

## 1. Weather Tool — Open-Meteo

The weather toolkit resolves a human-readable location with the Open-Meteo geocoding endpoint, then requests current and daily weather data. The forecast request uses `timezone=auto`, which asks Open-Meteo to return timestamps in the location’s own time zone. Open-Meteo supports current conditions, daily variables, IANA time-zone values, and forecasts of up to 16 days. [2]

```text
User: “Will I need an umbrella in Osaka tomorrow?”
Tool: weather(location="Osaka, Japan", forecast_days=2)
```

The response includes temperature, apparent temperature, humidity, wind, rain probability, daily precipitation total, and a textual description derived from Open-Meteo’s published WMO weather codes. [2] This approach is more reliable than letting a model infer forecast conditions from an unlabelled numeric code.

| Valve | Default | Operational role |
| --- | ---: | --- |
| `timeout_seconds` | 12 | Bounds external API wait time. |
| `max_forecast_days` | 7 | Caps requested forecast length even though the provider supports up to 16 days. |

No API key is required for the documented public endpoint. Weather is time-sensitive; the tool emits the provider’s timestamp and source link so the model can distinguish an observation from a forecast.

## 2. Time Tool

The time-zone toolkit uses Python’s built-in `zoneinfo` data and accepts canonical IANA names such as `Asia/Singapore`, `Europe/London`, and `America/New_York`. It does not call an external service, so it remains usable during a network outage and does not expose a secret.

```text
User: “What time is it in São Paulo, and what is 09:00 there in Berlin?”
Tools:
  time_in_zone(time_zone="America/Sao_Paulo")
  compare_time_zones(first_time_zone="America/Sao_Paulo", second_time_zone="Europe/Berlin", reference_hour_24=9)
```

The comparison intentionally reports dates as well as hours, since a conversion can cross midnight. Its difference is calculated using current UTC offsets, so daylight-saving changes are reflected at the current date rather than treated as a fixed annual rule.

| Method | Good prompt pattern | Result |
| --- | --- | --- |
| `time_in_zone` | “What time is it in `Asia/Tokyo`?” | Current local date, time, UTC offset, and daylight-saving status. |
| `compare_time_zones` | “Convert 14:00 in `Europe/Paris` to `America/Los_Angeles`.” | Two-zone table and a dated conversion. |
| `list_matching_time_zones` | “Find the IANA zone for Manila.” | Candidate canonical zone names. |

## 3. Terminal Tool — Daytona

The Daytona terminal tool is deliberately **not** a host-shell tool. It creates a disposable Daytona sandbox, executes an approved short command, returns bounded output, and attempts to delete the sandbox in a `finally` block. Daytona’s process module supports command execution in sandboxes with working-directory and timeout controls. [3]

```text
User: “What Python version is available?”
Tool: run_sandbox_command(command="python --version", explanation="Check interpreter availability")
```

The starter policy rejects shell chaining, redirection, substitution, package installation, privilege elevation, network utilities, Git writes, and destructive commands. It allows only administrator-configured prefixes such as `python --version`, `ls`, `pwd`, `grep`, and read-only Git inspection.

| Valve | Default | Why it exists |
| --- | ---: | --- |
| `command_timeout_seconds` | 20 | Prevents a long-running request from consuming sandbox capacity. |
| `maximum_command_characters` | 500 | Prevents prompt-produced command blobs. |
| `maximum_output_characters` | 12,000 | Stops oversized responses from crowding chat context. |
| `allowed_command_prefixes` | Short inspection list | Provides a reviewable, least-privilege policy. |

> **Do not treat a deny list as a complete security boundary.** Restrict Daytona tool access to trusted users; use disposable sandboxes, scoped network access, audit logs, limited credentials, and a short timeout. Review any new permitted prefix before adding it. [3]

## 4. Wikipedia Lookup Tool

The Wikipedia toolkit provides two bounded public-reference functions. `lookup_wikipedia` returns the lead summary of an exact article title; `search_wikipedia` returns a small linked result list. It avoids scraping arbitrary HTML and gives the model a direct source URL for further reading.

```text
lookup_wikipedia(topic="Ada Lovelace", language="en")
search_wikipedia(query="history of solar power", language="en")
```

This tool is useful for introductions and orientation, not as a sole authority for medical, legal, financial, or controversial claims. For high-stakes answers, pair it with primary sources or domain-specific documentation.

## 5. Public URL Metadata Tool

`url_metadata.py` performs a limited metadata inspection of a **public** HTTP(S) page. It checks the scheme, blocks localhost and non-global resolved addresses, does not follow redirects, limits read size, and returns a title, description, canonical URL, status code, and short text preview.

| Safeguard | Implementation intention |
| --- | --- |
| Scheme validation | Accepts only explicit `http://` and `https://` URLs. |
| Local-address blocking | Rejects loopback, private, link-local, multicast, reserved, and unspecified addresses. |
| Redirect restraint | Returns the `Location` target rather than following it. |
| Content limit | Reads only a configured prefix of an HTML response. |
| Metadata-only output | Does not upload, submit, authenticate, or execute page content. |

These checks reduce, but do not eliminate, server-side request forgery risk. Production deployments should additionally enforce egress controls at the network layer and treat all remote content as untrusted data. [4]

## 6. Text Utilities Tool

The text toolkit is entirely local and deterministic. It counts characters, words, lines, paragraphs, approximate sentences, and frequent words; it can create an ASCII URL slug; and it calculates a SHA-256 digest of the exact supplied UTF-8 text.

```text
analyze_text(text="Draft release notes …")
make_slug(text="Chapter 1: Open WebUI Tools")
hash_text(text="Exact text to verify")
```

This is the lowest-risk collection in the chapter because it does not make a network request, read a local file, or execute a process. Its configurable maximum length protects the host from unexpectedly large inputs.

## Operational checklist

| Check | Weather | Time | Daytona | Wikipedia | URL metadata | Text utilities |
| --- | --- | --- | --- | --- | --- | --- |
| Works without a secret | Yes | Yes | No | Yes | Yes | Yes |
| Makes an external request | Yes | No | Yes | Yes | Yes | No |
| Should be enabled for all users by default | Usually | Usually | No | Usually | With review | Usually |
| Needs a service-specific test | Yes | No | Yes | Yes | Yes | No |
| Needs output/cost cap | Yes | Low | Yes | Yes | Yes | Yes |

## Troubleshooting

If an imported tool does not appear to be callable, first check that it retains its top-level metadata and contains a class named `Tools`. Verify that tool methods are typed and asynchronous, and check server logs for an unavailable dependency. For Daytona, verify credentials and sandbox policy separately; never paste a service credential into a chat prompt or source file. [1] [3]

## References

[1] [Open WebUI — Tool Development](https://docs.openwebui.com/features/extensibility/plugin/tools/development/)

[2] [Open-Meteo — Weather Forecast API](https://open-meteo.com/en/docs)

[3] [Daytona — Process and Code Execution](https://www.daytona.io/docs/en/process-code-execution/)

[4] [OWASP — Server-Side Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
