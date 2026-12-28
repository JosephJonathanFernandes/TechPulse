# TechPulse — Source Policy (`SOURCE_POLICY.md`)

## 1. Collection Principles
- **Official feeds & APIs first**: Prefer RSS/Atom feeds and official JSON APIs (e.g., CISA KEV catalog, NIST NVD API v2, arXiv feeds) over HTML scraping.
- **No indiscriminate scraping**: Respect `robots.txt`, site terms of service, and conservative per-host rate limits. Send a transparent `User-Agent` header.
- **Fault isolation**: Every source runs independently; network timeouts or malformed feeds are recorded in `collection_runs` and `sources.last_error` without interrupting other sources.

## 2. Reliability Score Rubric (0–100)
| Tier | Range | Examples |
|---|---|---|
| Primary Official / Standards / Gov Advisory | 92–100 | CISA Advisories, CISA KEV, NIST NVD, NIST News |
| First-party Research & Lab Blogs | 85–94 | OpenAI, Google DeepMind, Google Research, Microsoft Research, IBM Quantum, NVIDIA Technical Blog, Cloudflare Blog |
| Peer-reviewed / Preprint / Engineering Societies | 80–90 | arXiv (`cs.AI`, `cs.CL`, `cs.LG`, `quant-ph`), ACM CACM, IEEE Spectrum |
| Reputable Specialist Journalism & Open-source Hubs | 74–85 | Hugging Face, Krebs on Security, Schneier on Security, MIT News AI, MIT Technology Review |

## 3. Source Credibility vs Event Verification
A reputable publisher can still report an unconfirmed claim or rumor. TechPulse tracks these independently:
- `credibility` (0–100): Property of the **source(s)** covering the event.
- `verification_status`: Property of the **event**:
  - `confirmed`: Official primary source advisory/release, KEV entry, or peer-reviewed/first-party announcement without hedging language.
  - `reported`: Covered by reputable source(s) without primary official confirmation.
  - `unverified`: Contains rumor/leak/alleged/unconfirmed indicators; blocked from triggering automated critical alerts regardless of source reputation.
