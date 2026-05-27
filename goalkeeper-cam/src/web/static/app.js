/* Goalkeeper Cam — dashboard auto-refresh and UI logic */

"use strict";

// ---------------------------------------------------------------------------
// Status auto-refresh (every 2 s, no full page reload)
// ---------------------------------------------------------------------------

function formatUptime(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}

function applyStatus(s) {
  const setText = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };

  setText("live-state", s.state);
  setText("live-disk", s.free_disk_gb + " GB");
  setText("live-temp", s.cpu_temp_c !== null ? s.cpu_temp_c + "°C" : "—");
  setText("live-clips", s.clips_today);
  setText("live-uptime", formatUptime(s.uptime_seconds));
  setText("live-preroll", s.preroll_frames + " frames");

  // Update state badge colour
  const badge = document.getElementById("state-badge");
  if (badge) {
    badge.textContent = s.state;
    badge.className = "badge badge--" + s.state.toLowerCase();
  }
}

function startStatusPolling() {
  // Only run on the dashboard page
  if (!document.getElementById("live-state")) return;

  const poll = async () => {
    try {
      const resp = await fetch("/api/status");
      if (resp.ok) applyStatus(await resp.json());
    } catch (_) {
      // silently ignore network hiccups
    }
  };

  setInterval(poll, 2000);
}

// ---------------------------------------------------------------------------
// Clip deletion
// ---------------------------------------------------------------------------

let _pendingDelete = null;

function deleteClip(date, filename) {
  _pendingDelete = { date, filename };
  const modal = document.getElementById("confirm-modal");
  if (modal) modal.style.display = "flex";
}

function bindConfirmModal() {
  const modal = document.getElementById("confirm-modal");
  if (!modal) return;

  document.getElementById("confirm-yes").addEventListener("click", async () => {
    modal.style.display = "none";
    if (!_pendingDelete) return;
    const { date, filename } = _pendingDelete;
    _pendingDelete = null;

    try {
      const resp = await fetch(`/clips/delete/${date}/${encodeURIComponent(filename)}`, {
        method: "POST",
      });
      if (resp.ok) {
        // Remove the card from the DOM
        const cardId = "clip-" + filename.replace(/\./g, "-");
        const card = document.getElementById(cardId);
        if (card) card.remove();
      }
    } catch (err) {
      alert("Delete failed: " + err.message);
    }
  });

  document.getElementById("confirm-no").addEventListener("click", () => {
    modal.style.display = "none";
    _pendingDelete = null;
  });

  // Close on overlay click
  modal.addEventListener("click", (e) => {
    if (e.target === modal) {
      modal.style.display = "none";
      _pendingDelete = null;
    }
  });
}

// ---------------------------------------------------------------------------
// Settings form
// ---------------------------------------------------------------------------

function bindSettingsForm() {
  const form = document.getElementById("settings-form");
  if (!form) return;

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const status = document.getElementById("save-status");

    const data = {};
    new FormData(form).forEach((val, key) => {
      data[key] = val;
    });
    // Checkbox: present in FormData only when checked
    const cb = form.querySelector('[name="auto_cleanup_oldest"]');
    if (cb) data["auto_cleanup_oldest"] = cb.checked;

    try {
      const resp = await fetch("/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const json = await resp.json();
      if (json.ok) {
        status.textContent = "Saved";
        status.className = "save-status save-status--ok";
      } else {
        status.textContent = "Error: " + (json.error || "unknown");
        status.className = "save-status save-status--err";
      }
    } catch (err) {
      status.textContent = "Network error";
      status.className = "save-status save-status--err";
    }

    setTimeout(() => { status.textContent = ""; }, 3000);
  });
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
  startStatusPolling();
  bindConfirmModal();
  bindSettingsForm();
});
