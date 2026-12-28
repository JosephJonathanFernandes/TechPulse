# TechPulse — Importance Scoring Methodology (`SCORING.md`)

TechPulse calculates event importance **deterministically and independently of any LLM**.

## 1. Formula
$$I = 0.25N + 0.25T + 0.20P + 0.15C + 0.15R$$

Each component is normalized to `[0, 100]` and stored alongside a structured list of reasons in `event_scores`. Every re-score appends a new row so historical progression is preserved.

| Factor | Weight | Deterministic Inputs |
|---|---|---|
| **Novelty (`N`)** | 0.25 | Breakthrough/release/zero-day/first-ever signals, article freshness relative to window, non-opinion framing. |
| **Technical Significance (`T`)** | 0.25 | Presence of CVE/CVSS, benchmark/architecture/algorithmic terminology, quantum error correction, compiler/kernel/cryptography depth, primary research paper origin. |
| **Potential Impact (`P`)** | 0.20 | Multi-source corroboration curve, critical ecosystem reach (cloud, OS kernels, enterprise infra, foundational AI models, cryptography, widespread frameworks). |
| **Source Credibility (`C`)** | 0.15 | Weighted average of attached source `reliability_score` values plus a small bonus for official/primary multi-source corroboration. |
| **Personal Relevance (`R`)** | 0.15 | Match score computed from `user_interests` weights for the event's classified primary/secondary tags (neutral baseline `50` if no interests configured). |

## 2. Priority Thresholds
| Score | Priority | Default Behavior |
|---|---|---|
| 85–100 | `critical` | Eligible for immediate alert (subject to 5-gate check) |
| 65–84 | `important` | Included in daily digest |
| 40–64 | `moderate` | Shown in dashboard & watchlist |
| 0–39 | `low` | Deprioritized / archived |

## 3. Confirmed Security Advisory Override
Confirmed high-severity cybersecurity advisories — specifically **CISA KEV entries**, **CVSS >= 9.0**, or **actively exploited zero-day CVEs** from sources with `reliability_score >= 90` and `verification_status != "unverified"` — trigger a dedicated override setting `priority = "critical"` and `priority_override = True`, with explicit audit rationale saved in `explanation`.
