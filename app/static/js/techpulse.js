/* TechPulse Dashboard Vanilla JS */

function escapeHtml(text) {
  if (text === null || text === undefined) return "";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function closeDrawer() {
  const drawer = document.getElementById("tpDrawer");
  const backdrop = document.getElementById("tpDrawerBackdrop");
  if (drawer) drawer.classList.remove("open");
  if (backdrop) backdrop.classList.remove("open");
}

async function openEventDrawer(eventId) {
  const drawer = document.getElementById("tpDrawer");
  const backdrop = document.getElementById("tpDrawerBackdrop");
  const body = document.getElementById("tpDrawerBody");
  if (!drawer || !body) return;

  body.innerHTML = `<div class="text-secondary py-4">Loading event #${escapeHtml(eventId)}…</div>`;
  drawer.classList.add("open");
  backdrop.classList.add("open");

  try {
    const resp = await fetch(`/api/events/${eventId}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const ev = await resp.json();

    const sb = ev.score_breakdown || {};
    const summary = ev.summary;
    const sourcesHtml = (ev.articles || [])
      .map(
        (a) => `<li class="mb-1">
          <a href="${escapeHtml(a.url)}" target="_blank" rel="noopener">${escapeHtml(a.title)}</a>
          <span class="text-secondary small"> · ${escapeHtml(a.source_name || "Source")}</span>
        </li>`
      )
      .join("");

    const summaryHtml = summary
      ? `<div class="mb-3">
           <div class="small text-uppercase text-info fw-bold mb-1">What Happened</div>
           <div class="small">${escapeHtml(summary.what_happened)}</div>
         </div>
         <div class="mb-3">
           <div class="small text-uppercase text-info fw-bold mb-1">What Is Technically New</div>
           <div class="small">${escapeHtml(summary.what_is_new)}</div>
         </div>
         <div class="mb-3">
           <div class="small text-uppercase text-warning fw-bold mb-1">Limitations</div>
           <div class="small">${escapeHtml(summary.limitations)}</div>
         </div>`
      : `<div class="p-2 rounded border border-secondary-subtle small text-secondary mb-3">
           No AI explanation generated yet (AI is optional / disabled by default). Reviewing raw source coverage below.
         </div>`;

    const tagsHtml = (ev.tags || [])
      .map((t) => `<span class="tp-tag-chip me-1 mb-1">${escapeHtml(t)}</span>`)
      .join("");

    body.innerHTML = `
      <div class="d-flex flex-wrap gap-1 mb-2">
        <span class="tp-badge tp-badge-${escapeHtml(ev.priority)}">${escapeHtml(ev.priority)}</span>
        <span class="tp-badge tp-badge-cat">${escapeHtml(ev.primary_category)}</span>
        <span class="tp-badge ${ev.verification_status === "confirmed" ? "tp-badge-confirmed" : ev.verification_status === "unverified" ? "tp-badge-unverified" : "tp-badge-low"}">
          ${escapeHtml(ev.verification_status)}
        </span>
      </div>
      <h5 class="fw-bold mb-2">${escapeHtml(ev.title)}</h5>
      <div class="small text-secondary mb-3">
        Score <strong class="text-light">${escapeHtml(ev.latest_score)}</strong>/100 ·
        ${escapeHtml(ev.article_count)} article(s) from ${escapeHtml(ev.source_count)} source(s)
      </div>
      <div class="mb-3">${tagsHtml}</div>

      <div class="tp-card mb-3">
        <div class="tp-card-title mb-2">Importance Breakdown</div>
        ${renderScoreBar("Novelty (25%)", sb.novelty)}
        ${renderScoreBar("Technical Sig. (25%)", sb.technical_significance)}
        ${renderScoreBar("Impact (20%)", sb.impact)}
        ${renderScoreBar("Credibility (15%)", sb.credibility)}
        ${renderScoreBar("Relevance (15%)", sb.relevance)}
      </div>

      ${summaryHtml}

      <div class="mb-3">
        <div class="small text-uppercase text-secondary fw-bold mb-1">Source Coverage</div>
        <ul class="small ps-3 mb-0">${sourcesHtml || "<li class='text-secondary'>No sources attached.</li>"}</ul>
      </div>

      <div class="d-flex gap-2 mt-4">
        <a href="/events/${escapeHtml(ev.id)}" class="btn btn-primary btn-sm flex-grow-1">Open Full Analysis</a>
        <button class="btn btn-outline-light btn-sm" onclick="toggleSaveEvent(${escapeHtml(ev.id)}, this)">
          ${ev.is_saved ? "Saved ★" : "Save ☆"}
        </button>
      </div>
    `;
  } catch (err) {
    body.innerHTML = `<div class="alert alert-danger small">Failed to load event details: ${escapeHtml(err.message)}</div>`;
  }
}

function renderScoreBar(label, value) {
  const num = Number(value || 0).toFixed(0);
  return `
    <div class="mb-2">
      <div class="d-flex justify-content-between small mb-1">
        <span class="text-secondary">${escapeHtml(label)}</span>
        <span class="fw-semibold">${num}</span>
      </div>
      <div class="tp-progress"><div class="tp-progress-bar" style="width:${Math.min(100, Math.max(0, Number(value || 0)))}%"></div></div>
    </div>`;
}

async function toggleSaveEvent(eventId, btn) {
  const resp = await fetch(`/api/events/${eventId}/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (resp.ok) {
    const data = await resp.json();
    if (btn) {
      btn.textContent = data.saved ? "Saved ★" : "Save ☆";
    }
  }
}

async function handleAlertAction(alertId, action) {
  const resp = await fetch(`/api/alerts/${alertId}/${action}`, { method: "POST" });
  if (resp.ok) {
    const el = document.getElementById(`alert-row-${alertId}`);
    if (el) el.remove();
  }
}

async function toggleSourceEnabled(sourceId, btn) {
  const resp = await fetch(`/api/sources/${sourceId}/toggle`, { method: "POST" });
  if (resp.ok) {
    const data = await resp.json();
    if (btn) {
      const en = data.source.enabled;
      btn.textContent = en ? "Enabled" : "Disabled";
      btn.className = en ? "btn btn-sm btn-outline-success" : "btn btn-sm btn-outline-secondary";
    }
  }
}

async function runSourceNow(sourceId, btn) {
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Running…";
  }
  try {
    const resp = await fetch("/api/collect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_id: sourceId }),
    });
    const data = await resp.json();
    alert(`Collection finished: ${data.new_articles} new article(s), ${data.new_events} new event(s).`);
    location.reload();
  } catch (err) {
    alert(`Collection error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Run";
    }
  }
}

async function sendTestNotification(kind) {
  const out = document.getElementById("testNotifResult");
  if (out) out.textContent = "Sending test notification…";
  const resp = await fetch("/api/notifications/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind }),
  });
  const data = await resp.json();
  if (out) {
    out.textContent = `Status: ${data.status} (notification #${data.notification_id})${data.error ? " — " + data.error : ""}\n\n${data.preview || ""}`;
  }
}

async function triggerSummarize(eventId, btn) {
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Generating…";
  }
  try {
    const resp = await fetch(`/api/events/${eventId}/summarize`, { method: "POST" });
    const data = await resp.json();
    if (!resp.ok) {
      alert(data.error || "Summarization failed.");
    } else {
      location.reload();
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Regenerate Explanation";
    }
  }
}

async function mergeEventSubmit(sourceEventId) {
  const sel = document.getElementById("mergeTargetSelect");
  if (!sel || !sel.value) return;
  const resp = await fetch(`/api/events/${sourceEventId}/merge`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_event_id: Number(sel.value) }),
  });
  const data = await resp.json();
  if (resp.ok && data.target_event) {
    window.location.href = `/events/${data.target_event.id}`;
  } else {
    alert(data.error || "Merge failed.");
  }
}

async function splitArticle(eventId, articleId) {
  if (!confirm("Split this article into its own standalone event?")) return;
  const resp = await fetch(`/api/events/${eventId}/split`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ article_id: articleId }),
  });
  const data = await resp.json();
  if (resp.ok) {
    location.reload();
  } else {
    alert(data.error || "Split failed.");
  }
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDrawer();
});

// --- V2 Connected Intelligence JS helpers ---

async function submitFeedback(eventId, action, btn) {
  const statusEl = document.getElementById("feedbackStatus");
  const resp = await fetch(`/api/events/${eventId}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
  const data = await resp.json();
  if (resp.ok) {
    if (statusEl) {
      statusEl.textContent = `Feedback recorded (${data.action}) — updated score: ${data.new_event_score}/100 across ${(data.updated_tags || []).length} topic weight(s).`;
    }
    if (btn && action === "studied") {
      btn.textContent = "Studied ✓";
      btn.className = "btn btn-sm btn-info";
    }
  } else if (statusEl) {
    statusEl.textContent = data.error || "Feedback failed.";
  }
}

async function handleSignalAction(signalId, action) {
  const resp = await fetch(`/api/signals/${signalId}/${action}`, { method: "POST" });
  if (resp.ok) {
    const el = document.getElementById(`signal-card-${signalId}`);
    if (el) el.remove();
  }
}

async function runAnomalyDetection(btn) {
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Analyzing…";
  }
  try {
    const resp = await fetch("/api/signals/detect", { method: "POST" });
    const data = await resp.json();
    if (resp.ok) {
      const s = data.anomaly_signals || {};
      const g = data.knowledge_graph || {};
      alert(`V2 analysis complete: ${g.total_relations || 0} graph edges (${g.cross_domain_bridges || 0} cross-domain), ${s.total_active_signals || 0} active signals.`);
      location.reload();
    } else {
      alert(data.error || "Detection failed.");
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Run Detection Now";
    }
  }
}

async function enrichPaper(paperId, btn) {
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Querying…";
  }
  try {
    const resp = await fetch(`/api/papers/${paperId}/enrich`, { method: "POST" });
    const data = await resp.json();
    if (resp.ok && data.success) {
      alert(data.message || "Citation metadata refreshed.");
      location.reload();
    } else {
      alert(data.error || data.message || "Citation enrichment disabled or failed.");
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Enrich";
    }
  }
}

async function testSourceConnection(sourceId, btn) {
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Testing…";
  }
  try {
    const resp = await fetch(`/api/sources/${sourceId}/test`, { method: "POST" });
    const data = await resp.json();
    if (data.ok) {
      const sample = (data.sample_titles || []).map(t => `• ${t}`).join("\n");
      alert(`OK (${data.latency_ms} ms) — found ${data.articles_found} item(s).\n${sample}`);
    } else {
      alert(`Failed (${data.latency_ms} ms): ${data.error || "Unknown error"}`);
    }
  } catch (err) {
    alert(`Request error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Test";
    }
  }
}

// --- V4 Search, Watchlist & Synthesis JS helpers ---

async function reindexSearch(btn) {
  if (btn) { btn.disabled = true; btn.textContent = "Reindexing…"; }
  try {
    const resp = await fetch("/api/search/reindex", { method: "POST" });
    const data = await resp.json();
    alert(`FTS5 index rebuilt: ${data.indexed} event(s) indexed.`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Rebuild FTS5 Index"; }
  }
}

async function evaluateWatchlists(btn) {
  if (btn) { btn.disabled = true; btn.textContent = "Scanning…"; }
  try {
    const resp = await fetch("/api/watchlists/evaluate", { method: "POST" });
    const data = await resp.json();
    alert(`Evaluated ${data.rules_evaluated} rule(s) across ${data.events_scanned} event(s): +${data.new_matches} new match(es).`);
    location.reload();
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Evaluate All Rules"; }
  }
}

async function toggleWatchRule(ruleId, btn) {
  const resp = await fetch(`/api/watchlists/${ruleId}/toggle`, { method: "POST" });
  if (resp.ok) {
    const data = await resp.json();
    const en = data.rule.enabled;
    btn.textContent = en ? "Enabled" : "Disabled";
    btn.className = en ? "btn btn-sm btn-outline-success py-0 px-2" : "btn btn-sm btn-outline-secondary py-0 px-2";
  }
}

async function deleteWatchRule(ruleId) {
  if (!confirm("Delete this watch rule and its matches?")) return;
  const resp = await fetch(`/api/watchlists/${ruleId}`, { method: "DELETE" });
  if (resp.ok) location.reload();
}

async function createWatchRuleSubmit(ev) {
  ev.preventDefault();
  const form = ev.target;
  const payload = {
    name: form.name.value.trim(),
    keywords: form.keywords.value.trim(),
    match_mode: form.match_mode.value,
    domains: form.domains.value.trim(),
    min_score: Number(form.min_score.value || 0),
    notify_on_match: form.notify_on_match.checked,
  };
  const resp = await fetch("/api/watchlists", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  if (resp.ok) {
    location.reload();
  } else {
    alert(data.error || "Could not create rule.");
  }
}

// --- V5 Feed Discovery & Briefing Snapshots ---

async function discoverFeedFromHomepage(btn) {
  const hpInput = document.getElementById("newSourceHomepage");
  const feedInput = document.getElementById("newSourceFeedUrl");
  const url = (hpInput && hpInput.value.trim()) || (feedInput && feedInput.value.trim());
  if (!url) {
    alert("Enter a Homepage URL (or site URL) first.");
    return;
  }
  if (btn) { btn.disabled = true; btn.textContent = "…"; }
  try {
    const resp = await fetch("/api/sources/discover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await resp.json();
    if (data.ok && data.candidates && data.candidates.length) {
      feedInput.value = data.candidates[0].feed_url;
      if (hpInput && !hpInput.value.trim()) hpInput.value = url;
    } else {
      alert(data.error || "No RSS/Atom feed <link> tags discovered on that page.");
    }
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Discover"; }
  }
}

async function saveBriefingSnapshot(briefingType, btn) {
  if (btn) { btn.disabled = true; }
  try {
    const resp = await fetch("/api/briefings/snapshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ briefing_type: briefingType }),
    });
    if (resp.ok) {
      location.reload();
    } else {
      alert("Failed to save briefing snapshot.");
    }
  } finally {
    if (btn) { btn.disabled = false; }
  }
}

// --- V6 Ops & Source Reset ---

async function runOpsAction(endpoint, payload, btn) {
  const out = document.getElementById("opsActionOutput");
  if (btn) btn.disabled = true;
  if (out) out.textContent = `Running ${endpoint}…`;
  try {
    const resp = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    });
    const data = await resp.json();
    if (out) out.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    if (out) out.textContent = `Error: ${err.message}`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function resetSourceQuarantine(sourceId, btn) {
  if (btn) btn.disabled = true;
  const resp = await fetch(`/api/sources/${sourceId}/reset`, { method: "POST" });
  if (resp.ok) {
    location.reload();
  } else if (btn) {
    btn.disabled = false;
    alert("Failed to reset source.");
  }
}

async function saveEventNotes(eventId, btn) {
  const input = document.getElementById(`note-input-${eventId}`);
  const statusEl = document.getElementById(`note-status-${eventId}`);
  if (!input) return;
  if (btn) btn.disabled = true;
  try {
    const resp = await fetch(`/api/events/${eventId}/notes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes: input.value }),
    });
    if (resp.ok && statusEl) {
      statusEl.textContent = "Saved ✓";
      setTimeout(() => { statusEl.textContent = ""; }, 2000);
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}
