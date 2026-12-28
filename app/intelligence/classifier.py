"""Multi-label domain and technical tag classifier with optional scikit-learn ML hook."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Weighted keyword patterns: (regex, weight)
CATEGORY_RULES: dict[str, list[tuple[str, float]]] = {
    "AI": [
        (r"\b(artificial intelligence|large language models?|llms?|foundation models?)\b", 2.5),
        (r"\b(neural networks?|transformers?|diffusion models?|multimodal|generative ai)\b", 2.0),
        (r"\b(openai|deepmind|anthropic|hugging face|gpt-?\d|gemini|claude|llama|mistral|qwen|deepseek)\b", 2.5),
        (r"\b(reinforcement learning|fine-?tuning|machine learning|deep learning|ai agents?|reasoning models?)\b", 2.2),
        (r"\b(inference|rag|retrieval[- ]augmented|embeddings?|benchmarks?|tokenizers?|rlhf|dpo)\b", 1.5),
        (r"\b(ai[- ]assisted|ai[- ]powered|ai model|ai safety|alignment|weights? released)\b", 1.8),
        (r"\b(cs\.ai|cs\.cl|cs\.lg|alphafold|protein folding|world model)\b", 2.0),
    ],
    "CYBERSECURITY": [
        (r"\b(cve-\d{4}-\d{4,7}|cvss|zero[- ]day|0[- ]day|cisa|kev|nvd|cert-?in)\b", 3.0),
        (r"\b(vulnerabilit(?:y|ies)|exploits?|actively exploited|ransomware|malware|botnets?|phishing)\b", 2.5),
        (r"\b(remote code execution|rce|privilege escalation|sql injection|xss|buffer overflow|heap overflow|ssrf)\b", 2.6),
        (r"\b(cybersecurity|infosec|advisory|security patch|threat actors?|apt\d+|backdoor|supply[- ]chain attack)\b", 2.4),
        (r"\b(cryptograph(?:y|ic)|post[- ]quantum cryptography|tls|ssl|authentication bypass|credential theft|firewall|vpn)\b", 2.2),
        (r"\b(breach|incident response|rootkit|bpfdoor|webshell|ddos|network security|sandbox escape)\b", 2.2),
    ],
    "QUANTUM": [
        (r"\b(quantum comput(?:er|ing|ers)|qubits?|logical qubits?|physical qubits?)\b", 3.0),
        (r"\b(quantum error correction|qec|surface codes?|color codes?|fault[- ]tolerant quantum|below[- ]threshold)\b", 3.0),
        (r"\b(ibm quantum|google quantum ai|quantinuum|ionq|rigetti|d-wave|quant-ph)\b", 2.8),
        (r"\b(superconducting qubits?|trapped[- ]ion|photonic quantum|neutral[- ]atom|quantum processor|quantum supremacy|quantum advantage)\b", 2.6),
        (r"\b(entanglement|quantum gate|quantum simulator|quantum circuit|cryogenics?|dilution refrigerator)\b", 2.0),
        (r"\b(post[- ]quantum|pqc|lattice[- ]based|ml-?kem|ml-?dsa)\b", 2.2),
    ],
    "COMPUTER_SCIENCE": [
        (r"\b(distributed systems?|consensus|raft|paxos|byzantine|replication|sharding|database engine)\b", 2.5),
        (r"\b(compilers?|llvm|gcc|rust compiler|jit|webassembly|wasm|garbage collection|runtime)\b", 2.5),
        (r"\b(operating systems?|linux kernel|ebpf|scheduler|virtual memory|file systems?|networking stack|tcp|quic|bgp)\b", 2.4),
        (r"\b(algorithms?|complexity theory|formal verification|sat solver|type systems?|programming languages?)\b", 2.3),
        (r"\b(open[- ]source|github repository|specification|rfc \d+|ieee|acm|cacm|arxiv)\b", 1.5),
        (r"\b(graph neural|cache coherence|lock[- ]free|concurrency|memory safety)\b", 2.2),
    ],
    "EMERGING_TECH": [
        (r"\b(semiconductors?|euv|lithography|tsmc|asml|chiplets?|2nm|3nm|wafer|transistors?|asic|fpga|npu)\b", 2.8),
        (r"\b(robotics?|humanoid robots?|autonomous vehicles?|lidar|slam|drones?|embodied ai|actuator)\b", 2.6),
        (r"\b(biotech|crispr|brain[- ]computer interface|bci|spatial computing|augmented reality|solid[- ]state battery|fusion energy)\b", 2.4),
        (r"\b(silicon photonics|optical interconnect|neuromorphic|edge computing|hbm4|gpu architecture|blackwell|rubin)\b", 2.4),
        (r"\b(satellite|low[- ]earth orbit|6g|wearables?|hardware accelerator|3d printing)\b", 1.8),
    ],
    "INDUSTRY": [
        (r"\b(acquisition|acquires?|merger|funding round|series [a-d]|ipo|valuation|earnings|revenue|quarterly results)\b", 2.3),
        (r"\b(regulation|compliance|eu ai act|antitrust|policy|export controls?|standards body|executive order|lawsuit)\b", 2.2),
        (r"\b(data centers?|cloud infrastructure|hyperscaler|capex|power grid|nuclear power|supply chain)\b", 2.0),
        (r"\b(microsoft|google|nvidia|apple|amazon|meta|amd|intel|ibm|cisco|cloudflare)\b", 1.2),
        (r"\b(enterprise adoption|partnership|roadmap|developer platform|cloud outage|sla)\b", 1.6),
    ],
}

SECONDARY_TAG_RULES: dict[str, str] = {
    "LLM": r"\b(llm|llms|large language model|gpt-?\d|claude|gemini|llama|mistral|qwen|deepseek|foundation model|transformer)\b",
    "AGENTS": r"\b(ai agents?|agentic|multi[- ]agent|tool use|autonomous agent|coding agent)\b",
    "MACHINE_LEARNING": r"\b(machine learning|scikit-learn|gradient boosting|regression|classification|feature engineering|cs\.lg)\b",
    "DEEP_LEARNING": r"\b(deep learning|neural network|diffusion|backpropagation|convolutional|transformer|gpu training)\b",
    "OPEN_SOURCE": r"\b(open[- ]source|apache 2\.0|mit license|open[- ]weights?|github|hugging face)\b",
    "CVE": r"\b(cve-\d{4}-\d{4,7}|cvss|nvd|kev)\b",
    "ZERO_DAY": r"\b(zero[- ]day|0[- ]day|actively exploited|in the wild)\b",
    "NETWORK_SECURITY": r"\b(firewall|vpn|bgp|ddos|tls|dns|network security|perimeter|ssl vpn|router|switch)\b",
    "CRYPTOGRAPHY": r"\b(cryptograph(?:y|ic)|encryption|post[- ]quantum|pqc|lattice|ml-?kem|ml-?dsa|rsa|ecc|zero[- ]knowledge|zk-?snark)\b",
    "QUANTUM_ERROR_CORRECTION": r"\b(quantum error correction|qec|surface code|logical qubit|below[- ]threshold|fault[- ]tolerant)\b",
    "QUANTUM_HARDWARE": r"\b(superconducting|trapped[- ]ion|neutral[- ]atom|photonic|cryogenic|qubit processor|quantum chip)\b",
    "DISTRIBUTED_SYSTEMS": r"\b(distributed systems?|consensus|raft|paxos|sharding|replication|kubernetes|microservices?|database)\b",
    "COMPILER": r"\b(compiler|llvm|gcc|jit|bytecode|webassembly|wasm|optimizer)\b",
    "SEMICONDUCTOR": r"\b(semiconductor|tsmc|asml|euv|chiplet|2nm|3nm|asic|fpga|npu|hbm|silicon|gpu)\b",
    "ROBOTICS": r"\b(robot|robotics|humanoid|actuator|autonomous vehicle|lidar|slam|embodied)\b",
    "INFRASTRUCTURE": r"\b(data center|cloud|outage|hyperscaler|kubernetes|grid|power|networking|cdn)\b",
    "RESEARCH_PAPER": r"\b(arxiv|paper|preprint|peer[- ]reviewed|abstract|study|proceedings|cs\.ai|cs\.cl|cs\.lg|quant-ph)\b",
}

_COMPILED_CATEGORIES = {
    cat: [(re.compile(pat, re.I), weight) for pat, weight in rules]
    for cat, rules in CATEGORY_RULES.items()
}
_COMPILED_TAGS = {
    tag: re.compile(pat, re.I) for tag, pat in SECONDARY_TAG_RULES.items()
}


@dataclass
class ClassificationResult:
    primary_category: str
    categories: dict[str, float] = field(default_factory=dict)  # category -> confidence
    secondary_tags: dict[str, float] = field(default_factory=dict)  # tag -> confidence


class MLClassifier:
    """Optional CPU-friendly scikit-learn multi-label classifier hook (TF-IDF + OVR LogReg)."""

    def __init__(self) -> None:
        self._vectorizer = None
        self._clf = None
        self._classes: list[str] = []

    @property
    def is_trained(self) -> bool:
        return self._vectorizer is not None and self._clf is not None

    def fit(self, texts: list[str], label_lists: list[list[str]]) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.multiclass import OneVsRestClassifier
        from sklearn.preprocessing import MultiLabelBinarizer

        mlb = MultiLabelBinarizer()
        y = mlb.fit_transform(label_lists)
        self._classes = list(mlb.classes_)
        self._vectorizer = TfidfVectorizer(max_features=4000, ngram_range=(1, 2))
        X = self._vectorizer.fit_transform(texts)
        self._clf = OneVsRestClassifier(LogisticRegression(max_iter=500))
        self._clf.fit(X, y)

    def predict_proba_map(self, text: str) -> dict[str, float]:
        if not self.is_trained:
            return {}
        X = self._vectorizer.transform([text])
        probs = self._clf.predict_proba(X)[0]
        return {
            cls: float(prob)
            for cls, prob in zip(self._classes, probs)
            if prob >= 0.45
        }


def classify_text(
    title: str,
    description: str = "",
    source_category: str | None = None,
    metadata: dict | None = None,
    ml_classifier: MLClassifier | None = None,
) -> ClassificationResult:
    """Multi-label classification into primary domains and secondary technical tags."""
    title_text = title or ""
    desc_text = description or ""
    combined = f"{title_text} {desc_text}"

    raw_scores: dict[str, float] = {}
    for cat, rules in _COMPILED_CATEGORIES.items():
        score = 0.0
        for pattern, weight in rules:
            if pattern.search(title_text):
                score += weight * 1.35
            elif pattern.search(desc_text):
                score += weight * 0.9
        if score > 0:
            raw_scores[cat] = score

    # Slight domain prior from the source registry when text is borderline
    if source_category and source_category.upper() in _COMPILED_CATEGORIES:
        sc = source_category.upper()
        if sc in raw_scores:
            raw_scores[sc] += 0.6
        elif not raw_scores:
            raw_scores[sc] = 1.0

    # Metadata hints
    if metadata:
        if metadata.get("is_kev") or metadata.get("cve_id"):
            raw_scores["CYBERSECURITY"] = max(raw_scores.get("CYBERSECURITY", 0.0), 5.0)
        if metadata.get("is_research_paper"):
            if source_category and source_category.upper() == "QUANTUM":
                raw_scores["QUANTUM"] = max(raw_scores.get("QUANTUM", 0.0), 3.0)

    # Optional ML blending
    if ml_classifier and ml_classifier.is_trained:
        for cat, prob in ml_classifier.predict_proba_map(combined).items():
            raw_scores[cat] = raw_scores.get(cat, 0.0) + prob * 2.5

    if not raw_scores:
        fallback = (source_category or "INDUSTRY").upper()
        raw_scores[fallback] = 1.0

    sorted_cats = sorted(raw_scores.items(), key=lambda kv: kv[1], reverse=True)
    primary = sorted_cats[0][0]
    top_score = sorted_cats[0][1]

    # Multi-label threshold: keep primary + any secondary category with meaningful signal
    selected_categories: dict[str, float] = {}
    for cat, score in sorted_cats:
        conf = round(min(0.99, score / max(top_score, 3.0)), 3)
        if cat == primary:
            selected_categories[cat] = round(min(0.99, max(0.65, score / 4.0)), 3)
        elif score >= 1.9 or (score >= 1.5 and score >= 0.42 * top_score):
            selected_categories[cat] = round(min(0.95, max(0.45, conf)), 3)

    # Secondary tags
    secondary_tags: dict[str, float] = {}
    for tag, pattern in _COMPILED_TAGS.items():
        if pattern.search(title_text):
            secondary_tags[tag] = 0.92
        elif pattern.search(desc_text):
            secondary_tags[tag] = 0.78

    if metadata:
        if metadata.get("is_kev") or metadata.get("cve_id"):
            secondary_tags["CVE"] = 0.99
        if metadata.get("actively_exploited"):
            secondary_tags["ZERO_DAY"] = 0.92
        if metadata.get("is_research_paper"):
            secondary_tags["RESEARCH_PAPER"] = 0.96

    return ClassificationResult(
        primary_category=primary,
        categories=selected_categories,
        secondary_tags=secondary_tags,
    )
