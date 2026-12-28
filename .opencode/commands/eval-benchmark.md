---
description: Run the 100-article TechPulse evaluation benchmark and check all target thresholds.
agent: intelligence-auditor
subtask: true
---

Run the 100-article evaluation benchmark:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
```

Compare each metric against the thresholds in `tests/test_reliability.py` (`critical_alert_precision >= 0.90`, `clustering_precision >= 0.85`, `clustering_recall >= 0.80`, `classification_micro_f1 >= 0.85`, `duplicate_notification_rate == 0.0`). Summarize any metric regressions or timestamp-aging effects. Additional focus: $ARGUMENTS
