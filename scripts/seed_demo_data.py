"""Populate instance/techpulse.db with realistic offline demo events & verified summaries."""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.collectors.base import RawArticle, canonicalize_url
from app.extensions import db, utcnow
from app.models import Event, Source, Summary
from app.services.event_service import get_default_user
from app.services.news_service import ingest_raw_articles_batch
from scripts.seed_sources import seed_all


def seed_demo() -> dict:
    app = create_app()
    with app.app_context():
        db.create_all()
        seed_all()
        user = get_default_user()
        sources = {s.name: s for s in Source.query.all()}
        now = utcnow()

        demo_rows = [
            # Cluster 1: Critical actively exploited CISA KEV CVE (3 sources)
            (
                "CISA Known Exploited Vulnerabilities (KEV)",
                "CISA KEV: CVE-2026-41102 — Cisco IOS XE Remote Code Execution Vulnerability",
                "https://nvd.nist.gov/vuln/detail/CVE-2026-41102",
                "Cisco IOS XE web management interface contains an authentication bypass allowing unauthenticated remote code execution. Actively exploited in the wild and added to the CISA KEV catalog.",
                now - timedelta(hours=3),
                {"is_kev": True, "actively_exploited": True, "cve_id": "CVE-2026-41102", "cvss_score": 9.8},
            ),
            (
                "CISA Cybersecurity Advisories",
                "Emergency Advisory: Actively Exploited CVE-2026-41102 in Cisco IOS XE Routers",
                "https://www.cisa.gov/news-events/alerts/2026/12/27/cisco-ios-xe-cve-2026-41102",
                "CISA confirms active exploitation of CVE-2026-41102 targeting exposed Cisco IOS XE enterprise routers and urges immediate patching and disabling HTTP/HTTPS management exposure.",
                now - timedelta(hours=2),
                {"actively_exploited": True, "cve_id": "CVE-2026-41102", "cvss_score": 9.8},
            ),
            (
                "Krebs on Security",
                "Threat Actors Exploit Cisco IOS XE CVE-2026-41102 to Deploy Persistent Implants",
                "https://krebsonsecurity.com/2026/12/cisco-ios-xe-cve-2026-41102-implants",
                "Incident responders report threat actors chaining CVE-2026-41102 on unpatched Cisco IOS XE gateways to establish stealthy persistence and exfiltrate network configs.",
                now - timedelta(hours=1),
                {"cve_id": "CVE-2026-41102"},
            ),
            # Cluster 2: Quantum error correction milestone (2 sources)
            (
                "Google Research & Quantum AI Blog",
                "Below-Threshold Quantum Error Correction Achieved on Distance-7 Surface Code Processor",
                "https://research.google/blog/below-threshold-distance-7-surface-code-2026",
                "Google Quantum AI demonstrates exponential suppression of logical error rates scaling from distance-3 to distance-5 and distance-7 surface code logical qubits on a cryogenic superconducting processor.",
                now - timedelta(hours=8),
                {"is_research_paper": True},
            ),
            (
                "IBM Quantum Blog",
                "Analysis: Scaling Surface Code Logical Qubits Below the Fault-Tolerant Threshold",
                "https://www.ibm.com/quantum/blog/surface-code-distance-7-threshold-analysis",
                "Commentary on the newly published distance-7 surface code logical qubit error-correction results and decoder latency constraints for practical fault-tolerant quantum computing.",
                now - timedelta(hours=6),
                {},
            ),
            # Cluster 3: Frontier AI reasoning model release (2 sources)
            (
                "OpenAI News",
                "Introducing OpenAI Reasoner-2: Sparse Mixture-of-Experts Reasoning Model",
                "https://openai.com/news/introducing-reasoner-2-moe",
                "OpenAI officially releases Reasoner-2, a sparse mixture-of-experts reasoning model with native tool use, improved formal verification benchmarks, and lower inference latency.",
                now - timedelta(hours=10),
                {},
            ),
            (
                "Hugging Face Blog",
                "Evaluating OpenAI Reasoner-2 Against Open-Weights Reasoning Models on Math & Code",
                "https://huggingface.co/blog/evaluating-reasoner-2-open-weights",
                "Independent benchmark evaluation comparing Reasoner-2 sparse mixture-of-experts inference cost and accuracy on code generation, compiler tasks, and multi-step math.",
                now - timedelta(hours=7),
                {},
            ),
            # Cluster 4: AI Research paper (arXiv)
            (
                "arXiv cs.LG",
                "FlashKV-Quant: Sub-4-Bit KV-Cache Compression for Long-Context LLM Inference",
                "https://arxiv.org/abs/2612.19042",
                "This preprint introduces an outlier-aware KV-cache quantization algorithm reducing GPU memory footprint by 4.2x for 128K-context transformer inference with under 0.4% perplexity degradation.",
                now - timedelta(hours=18),
                {"is_research_paper": True},
            ),
            # Cluster 5: Computer Science / Linux Kernel eBPF
            (
                "Cloudflare Engineering Blog",
                "Zero-Copy Packet Filtering in Linux Kernel 6.14 Using Verified eBPF Arenas",
                "https://blog.cloudflare.com/zero-copy-ebpf-arenas-linux-614",
                "Deep dive into using memory-safe eBPF arenas and compiler optimizations in Linux kernel 6.14 to cut distributed DDoS mitigation CPU overhead by 31% across global edge servers.",
                now - timedelta(hours=22),
                {},
            ),
            # Cluster 6: Post-Quantum Cryptography standard update
            (
                "NIST Information Technology & Quantum News",
                "NIST Releases Final Migration Profile for ML-KEM and ML-DSA Post-Quantum Cryptography",
                "https://www.nist.gov/news-events/news/2026/12/ml-kem-ml-dsa-migration-profile",
                "NIST publishes final enterprise migration guidance for lattice-based ML-KEM key encapsulation and ML-DSA signatures to replace RSA and ECC ahead of quantum threats.",
                now - timedelta(hours=28),
                {},
            ),
            # Cluster 7: Semiconductor / Emerging Tech
            (
                "IEEE Spectrum Computing",
                "Optical Chiplet Interconnects Reach 3.2 Tbps per Package on 2nm Pilot Wafers",
                "https://spectrum.ieee.org/optical-chiplet-interconnects-2nm-pilot",
                "Silicon photonics researchers demonstrate 3.2 Tbps co-packaged optical chiplet links targeting AI data center memory bottlenecks with 40% lower energy per bit.",
                now - timedelta(days=2),
                {},
            ),
            # Cluster 8: AI Agent Security Research
            (
                "arXiv cs.AI",
                "Sandboxed Capability Tokens for Mitigating Prompt Injection in Autonomous AI Agents",
                "https://arxiv.org/abs/2612.20118",
                "A formal verification framework introducing least-privilege capability tokens that isolate untrusted tool outputs from autonomous LLM agent control flow.",
                now - timedelta(hours=14),
                {"is_research_paper": True},
            ),
            # Cluster 9: Unverified rumor (verifies anti-escalation!)
            (
                "MIT Technology Review",
                "Rumor: Unconfirmed Reports Suggest Major Chipmaker Testing Neuromorphic Laptop NPU",
                "https://www.technologyreview.com/2026/12/rumor-neuromorphic-laptop-npu",
                "Anonymous tips claim an unverified prototype neuromorphic semiconductor is allegedly entering internal testing, though no official benchmark or confirmation exists.",
                now - timedelta(hours=11),
                {},
            ),
            # Cluster 10: Microsoft / Distributed Systems
            (
                "Microsoft Research Blog",
                "Deterministic Simulation Testing for Geo-Distributed Consensus Protocols",
                "https://www.microsoft.com/en-us/research/blog/deterministic-simulation-raft-consensus",
                "Microsoft Research open-sources a deterministic fault-injection harness for formally testing Raft and Paxos distributed systems under asymmetric network partitions.",
                now - timedelta(days=3),
                {},
            ),
            # Cluster 11: Promotional item (should be filtered from events!)
            (
                "NVIDIA Technical Blog",
                "Sponsored Post: Register Now for Our Free Webinar and Save 30% With Promo Code",
                "https://developer.nvidia.com/blog/sponsored-webinar-promo-2026",
                "Limited-time offer! Sign up for our free webinar and visit our booth with this discount code.",
                now - timedelta(hours=5),
                {},
            ),
        ]

        items = []
        for src_name, title, url, desc, pub, meta in demo_rows:
            src = sources.get(src_name)
            if not src:
                continue
            items.append(
                (
                    src,
                    RawArticle(
                        title=title,
                        url=url,
                        canonical_url=canonicalize_url(url),
                        description=desc,
                        content=desc,
                        published_at=pub,
                        source_id=src.id,
                        metadata=meta,
                    ),
                )
            )

        stats = ingest_raw_articles_batch(
            items,
            user=user,
            reference_now=now,
            max_age_days=30,
            evaluate_alerts=True,
        )

        # Attach pre-verified, strictly grounded summaries for the top 3 headline events
        summary_specs = [
            (
                "CVE-2026-41102",
                {
                    "what_happened": "CISA added CVE-2026-41102 (CVSS 9.8), an authentication bypass leading to unauthenticated RCE in Cisco IOS XE web management interfaces, to its Known Exploited Vulnerabilities catalog.",
                    "what_is_new": "Confirmed active exploitation in the wild deploying persistent implants on exposed enterprise routers.",
                    "how_it_works": "Attackers bypass authentication on the exposed HTTP/HTTPS management interface to execute arbitrary code with elevated privileges and exfiltrate device configs.",
                    "why_it_matters": "Internet-facing routers sit at the network perimeter; compromise allows lateral movement, traffic interception, and persistent infrastructure control.",
                    "limitations": "Supplied sources do not yet disclose exact affected IOS XE minor version builds or full IOC hashes.",
                    "what_to_learn": "Study management-plane hardening, CVE/KEV triage workflows, and zero-trust separation of network control planes.",
                    "what_next": "Monitor Cisco PSIRT patch availability and CISA remediation deadlines for enterprise networks.",
                    "facts": [
                        "CVE-2026-41102 has a CVSS score of 9.8 and is listed in CISA KEV.",
                        "CISA recommends immediate patching and disabling exposed HTTP/HTTPS management.",
                    ],
                    "interp": [
                        "High-value perimeter exploits frequently escalate into multi-stage persistence campaigns across enterprise fleets.",
                    ],
                    "missing": "Specific patched version numbers and detailed packet-level exploit payloads are not in the supplied excerpts.",
                },
            ),
            (
                "Distance-7 Surface Code",
                {
                    "what_happened": "Google Quantum AI reported below-threshold quantum error correction scaling from distance-3 to distance-5 and distance-7 surface code logical qubits.",
                    "what_is_new": "Logical error rate drops exponentially as code distance increases, confirming operation below the physical error threshold on a superconducting chip.",
                    "how_it_works": "A surface code encodes one logical qubit across a 2D lattice of physical qubits; stabilizer measurements detect bit-flip and phase-flip errors without collapsing logical state.",
                    "why_it_matters": "Crossing the threshold is the core prerequisite for building arbitrarily reliable fault-tolerant quantum computers rather than noisy prototypes.",
                    "limitations": "Real-time classical decoder latency remains an engineering constraint; this is a laboratory milestone, not commercial fault-tolerant deployment.",
                    "what_to_learn": "Learn stabilizer formalism, surface codes, logical vs. physical qubit overhead, and cryogenic control electronics.",
                    "what_next": "Watch for larger code distances (d=9+) and demonstrations of fault-tolerant logical gates across multiple logical qubits.",
                    "facts": [
                        "Error suppression demonstrated across distance-3, distance-5, and distance-7 surface codes.",
                        "Implemented on a cryogenic superconducting quantum processor.",
                    ],
                    "interp": [
                        "Practical cryptographic risk still requires orders-of-magnitude more physical qubits and reliable multi-qubit logical operations.",
                    ],
                    "missing": "Exact physical qubit counts and cycle microsecond timings are not provided in the supplied excerpts.",
                },
            ),
            (
                "Reasoner-2",
                {
                    "what_happened": "OpenAI released Reasoner-2, a sparse mixture-of-experts (MoE) reasoning model featuring native tool use and lower inference latency.",
                    "what_is_new": "Combines sparse MoE routing with extended test-time reasoning and integrated formal verification tooling.",
                    "how_it_works": "A learned router activates only a small subset of expert feed-forward layers per token, reducing per-token compute while allocating extra inference steps to complex reasoning.",
                    "why_it_matters": "Independent evaluations on code, compiler tasks, and multi-step math inform build-vs-buy decisions against open-weights alternatives.",
                    "limitations": "Detailed architecture sizes, training compute budgets, and contamination-free benchmark audits are not disclosed in the supplied sources.",
                    "what_to_learn": "Explore sparse Mixture-of-Experts routing, test-time compute scaling, and reproducible LLM evaluation methodology.",
                    "what_next": "Compare latency-per-task and tool-use failure rates once open-weights labs release competing sparse reasoning checkpoints.",
                    "facts": [
                        "Reasoner-2 uses a sparse mixture-of-experts architecture with native tool use.",
                        "Hugging Face published an independent cost/accuracy comparison on math and code.",
                    ],
                    "interp": [
                        "MoE sparsity is becoming the dominant design lever to keep reasoning-token costs manageable in production.",
                    ],
                    "missing": "Parameter counts, active experts per token, and raw benchmark score tables are omitted in the excerpts.",
                },
            ),
        ]

        summaries_added = 0
        for substr, sdata in summary_specs:
            ev = Event.query.filter(Event.title.ilike(f"%{substr}%")).first()
            if ev and not ev.latest_summary:
                cites = [a.url for a in ev.articles]
                db.session.add(
                    Summary(
                        event_id=ev.id,
                        version=1,
                        what_happened=sdata["what_happened"],
                        what_is_new=sdata["what_is_new"],
                        how_it_works=sdata["how_it_works"],
                        technical_details=f"{sdata['what_is_new']} {sdata['how_it_works']}",
                        significance=sdata["why_it_matters"],
                        limitations=sdata["limitations"],
                        what_to_learn=sdata["what_to_learn"],
                        implications=sdata["what_next"],
                        facts_json=json.dumps(sdata["facts"]),
                        interpretation_json=json.dumps(sdata["interp"]),
                        citations_json=json.dumps(cites),
                        missing_info=sdata["missing"],
                        model_name="curated-demo-grounded",
                    )
                )
                summaries_added += 1
        db.session.commit()
        stats["summaries_added"] = summaries_added

        # Populate V2 knowledge graph, cross-domain bridges, research papers, and anomalies
        from app.intelligence.anomaly_detector import detect_all_anomalies
        from app.intelligence.citation_analyzer import analyze_all_research_events
        from app.intelligence.knowledge_graph import rebuild_knowledge_graph

        stats["knowledge_graph"] = rebuild_knowledge_graph(use_lsa=True)
        stats["research_papers"] = analyze_all_research_events()
        stats["anomaly_signals"] = detect_all_anomalies()
        return stats


if __name__ == "__main__":
    result = seed_demo()
    print(json.dumps({k: v for k, v in result.items() if k != "touched_events"}, indent=2))
