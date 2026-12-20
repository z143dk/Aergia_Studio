/* TSX Assist — Live Dashboard Application
   Wired 100% to real detector output served by tsx-assist/server.py:
   - Fetches discovered clips (/api/clips)
   - Loads real frame telemetry & summary (/api/trips/<clip_stem>)
   - Syncs HTML5 <video> playback to real frame-by-frame detector values (zero mocks)
   - Allows live detector re-run (POST /api/run)
   - Persists human false-alarm tags (POST /api/false-alarms/<clip_stem>)
   - Wires Trip Log JSON/CSV and False-Alarm JSONL/CSV exports

   SAFETY BOUNDARY: Warnings-only display. Zero vehicle control. */

(function () {
  "use strict";

  let clipsList = [];
  let currentTrip = null;
  let currentClipMeta = null;
  let lastChimeEventKey = "";
  let audioCtx = null;

  const REASON_OPTIONS = [
    ["", "-- Reason tag --"],
    ["shadow", "Road / bridge shadow"],
    ["bridge_joint", "Bridge joint / grate"],
    ["sun_glare", "Sun glare / washout"],
    ["merge_lane", "Merge / exit lane"],
    ["construction", "Construction zone"],
    ["camera_shake", "Camera mount shake"],
    ["transient_short_duration", "Transient spike (<0.55s)"],
    ["high_sun_glare_frame", "High sun glare"],
    ["low_lane_confidence_margin", "Low lane confidence"],
    ["other", "Other"],
  ];

  const STATUS_OPTIONS = [
    ["UNREVIEWED", "Unreviewed"],
    ["AUTO_FLAGGED_CANDIDATE", "Auto-Flagged Candidate"],
    ["CONFIRMED", "Confirmed Warning"],
    ["FALSE_ALARM", "False Alarm"],
    ["NEEDS_REVIEW", "Needs Review"],
  ];

  function esc(str) {
    return String(str === null || str === undefined ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function playAdvisoryChime(severity) {
    const toggle = document.getElementById("toggle-chime");
    if (!toggle || !toggle.checked) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === "suspended") audioCtx.resume();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.value = severity === "WARNING" ? 880 : 620;
      gain.gain.value = 0.06;
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start();
      osc.stop(audioCtx.currentTime + (severity === "WARNING" ? 0.18 : 0.11));
    } catch (_e) {
      /* Ignore audio autoplay blocks */
    }
  }

  function initTabs() {
    const buttons = document.querySelectorAll(".nav-btn[data-tab]");
    const panels = document.querySelectorAll(".tab-panel");
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-tab");
        buttons.forEach((b) => {
          const isAct = b === btn;
          b.classList.toggle("active", isAct);
          b.setAttribute("aria-selected", isAct ? "true" : "false");
        });
        panels.forEach((p) => {
          p.classList.toggle("active", p.id === "tab-" + target);
        });
      });
    });
  }

  function switchTab(tabName) {
    const btn = document.querySelector(`.nav-btn[data-tab="${tabName}"]`);
    if (btn) btn.click();
  }

  function findFrameAtTime(frames, t) {
    if (!frames || !frames.length) return null;
    let lo = 0;
    let hi = frames.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (frames[mid].timestamp_s <= t) lo = mid;
      else hi = mid - 1;
    }
    return frames[lo];
  }

  function updateHudForFrame(frame) {
    if (!frame || !currentTrip) return;

    const totalFrames = currentTrip.frames.length;
    const maxT = currentTrip.summary.video_meta.duration_s || 1;

    document.getElementById("frame-cursor-meta").textContent =
      `t = ${frame.timestamp_s.toFixed(2)}s · Frame ${frame.frame_idx + 1} / ${totalFrames}`;

    // Warning banner
    const warnBox = document.getElementById("hud-warning-box");
    const warnKicker = document.getElementById("hud-warning-kicker");
    const warnMsg = document.getElementById("hud-warning-msg");
    const sev = frame.highest_severity || "NONE";

    warnBox.className = "hud-warning-box" + (sev !== "NONE" ? " sev-" + sev : "");
    if (frame.warnings && frame.warnings.length > 0) {
      const top = frame.warnings[0];
      warnKicker.textContent = `${sev} · ${top.code}`;
      warnMsg.textContent = frame.warnings.map((w) => w.message).join(" | ");
      const key = `${top.code}_${Math.floor(frame.timestamp_s)}`;
      if (key !== lastChimeEventKey && (sev === "WARNING" || sev === "CAUTION")) {
        lastChimeEventKey = key;
        playAdvisoryChime(sev);
      }
    } else {
      warnKicker.textContent = "STATUS: ALL CLEAR";
      warnMsg.textContent = "Centered in lane with safe forward spacing (warnings-only advisory).";
    }

    // Lane state card
    document.getElementById("hud-lane-state").textContent = frame.lane_state;
    document.getElementById("hud-lane-conf").textContent =
      `Confidence: ${Math.round((frame.lane_confidence || 0) * 100)}%`;
    const offset = frame.lane_offset;
    const marker = document.getElementById("hud-offset-marker");
    if (offset !== null && offset !== undefined) {
      const clamped = Math.max(-1.0, Math.min(1.0, offset));
      const pct = ((clamped + 1.0) / 2.0) * 100;
      marker.style.left = `${pct.toFixed(1)}%`;
      document.getElementById("hud-lane-offset").textContent = `Offset: ${offset >= 0 ? "+" : ""}${offset.toFixed(2)}`;
    } else {
      marker.style.left = "50%";
      document.getElementById("hud-lane-offset").textContent = "Offset: n/a";
    }

    // Lead car card
    const leadDistEl = document.getElementById("hud-lead-dist");
    const brakePill = document.getElementById("hud-brake-pill");
    const closingEl = document.getElementById("hud-closing");
    const ttcEl = document.getElementById("hud-ttc");

    if (frame.lead_car_detected && frame.lead_car_distance_m !== null) {
      const m = frame.lead_car_distance_m;
      const ft = m * 3.28084;
      leadDistEl.textContent = `${m.toFixed(1)} m (${Math.round(ft)} ft)`;
      closingEl.textContent =
        frame.closing_rate_mps !== null
          ? `Closing: ${frame.closing_rate_mps >= 0 ? "+" : ""}${frame.closing_rate_mps.toFixed(1)} m/s`
          : "Closing: 0.0 m/s";
      ttcEl.textContent = frame.ttc_s !== null ? `TTC: ${frame.ttc_s.toFixed(1)} s` : "TTC: >25 s";
    } else {
      leadDistEl.textContent = "Clear Ahead";
      closingEl.textContent = "Closing: --";
      ttcEl.textContent = "TTC: --";
    }

    if (frame.brake_lights_cue) {
      brakePill.className = "badge badge-warning";
      brakePill.textContent = "BRAKE LIGHTS CUE";
    } else {
      brakePill.className = "badge badge-neutral";
      brakePill.textContent = "No Brake Cue";
    }

    // Glare diagnostics
    document.getElementById("hud-glare").textContent =
      `Glare Ratio: ${(frame.glare_ratio * 100).toFixed(1)}%`;

    if (window.TSXCharts) {
      window.TSXCharts.updatePlayhead(
        document.getElementById("telemetry-timeline"),
        frame.timestamp_s,
        maxT
      );
    }
  }

  function renderSummaryAndTables() {
    if (!currentTrip) return;
    const s = currentTrip.summary;
    const m = s.metrics;
    const vm = s.video_meta;
    const faSum = m.false_alarm_summary || {};

    // Provenance badge
    const badge = document.getElementById("footage-badge");
    if (s.footage_label === "USER_RECORDED_FOOTAGE" || s.footage_label === "REAL_COMMUTE") {
      badge.className = "badge badge-real";
      badge.textContent = `REAL FOOTAGE (${s.footage_label})`;
    } else if (s.footage_label === "SYNTHETIC_TEST_CLIP") {
      badge.className = "badge badge-simulated";
      badge.textContent = "SYNTHETIC TEST CLIP (CALIBRATION)";
    } else {
      badge.className = "badge badge-simulated";
      badge.textContent = "SIMULATED SAMPLE (NOT REAL DASHCAM)";
    }

    document.getElementById("video-title").textContent = `${s.clip_name} — Live Detector Output`;
    document.getElementById("clip-runtime-meta").textContent =
      `Processed ${vm.processed_frames} frames in ${s.processing_runtime_s}s (${s.processing_fps} fps)`;

    // KPI tiles
    document.getElementById("kpi-frames").textContent = String(vm.processed_frames);
    document.getElementById("kpi-duration").textContent = `${vm.duration_s.toFixed(2)}s @ ${vm.processed_fps} fps`;
    document.getElementById("kpi-min-dist").textContent =
      m.min_lead_distance_m !== null ? `${m.min_lead_distance_m.toFixed(1)} m` : "None";
    document.getElementById("kpi-lead-pct").textContent = `Lead detected ${m.lead_detected_pct}% of frames`;
    document.getElementById("kpi-max-offset").textContent = `${m.max_abs_lane_offset.toFixed(2)}`;
    document.getElementById("kpi-episodes").textContent = String(m.warning_episode_count);
    document.getElementById("kpi-fa-count").textContent =
      `${faSum.auto_flagged_candidates || 0} auto-flagged · ${faSum.false_alarms || 0} tagged false`;

    // Export links
    const stem = encodeURIComponent(s.clip_stem);
    document.getElementById("export-json").href = `/api/export/${stem}?format=json`;
    document.getElementById("export-csv").href = `/api/export/${stem}?format=csv`;
    document.getElementById("export-fa-jsonl").href = `/api/export/${stem}?format=false_alarms_jsonl`;
    document.getElementById("export-fa-csv").href = `/api/export/${stem}?format=false_alarms_csv`;

    // SVG Telemetry Timeline
    const videoEl = document.getElementById("trip-video");
    if (window.TSXCharts) {
      window.TSXCharts.renderTelemetryTimeline(
        document.getElementById("telemetry-timeline"),
        currentTrip.frames,
        s.episodes,
        s.thresholds,
        (targetT) => {
          videoEl.currentTime = targetT;
          const fr = findFrameAtTime(currentTrip.frames, targetT);
          updateHudForFrame(fr);
        }
      );
    }

    // False-Alarm KPIs & Events Table
    renderEventsTable();

    // Thresholds table on Safety tab
    const thBody = document.getElementById("thresholds-tbody");
    const th = s.thresholds || {};
    thBody.innerHTML = Object.keys(th)
      .map(
        (k) => `<tr><td><code>${esc(k)}</code></td><td><strong>${esc(th[k])}</strong></td></tr>`
      )
      .join("");
  }

  function renderEventsTable() {
    if (!currentTrip) return;
    const s = currentTrip.summary;
    const faSum = s.metrics.false_alarm_summary || {};
    const records = currentTrip.false_alarm_records || [];

    document.getElementById("fa-total").textContent = String(faSum.total_events || records.length);
    document.getElementById("fa-confirmed").textContent = String(faSum.confirmed || 0);
    document.getElementById("fa-false").textContent = String(faSum.false_alarms || 0);
    document.getElementById("fa-auto").textContent = String(faSum.auto_flagged_candidates || 0);

    const tbody = document.getElementById("events-tbody");
    if (!records.length) {
      tbody.innerHTML = '<tr><td colspan="5">No warning episodes fired on this clip.</td></tr>';
      return;
    }

    tbody.innerHTML = records
      .map((rec) => {
        const sevCls =
          rec.severity === "WARNING"
            ? "badge-warning"
            : rec.severity === "CAUTION"
            ? "badge-caution"
            : "badge-advisory";

        const peakTxt =
          rec.peak_value !== null && rec.peak_value !== undefined
            ? `${rec.peak_value} ${rec.unit || ""}`
            : "--";

        const autoTxt = rec.auto_false_alarm_candidate
          ? `<span class="badge badge-caution">Auto-Flagged</span><div style="font-size:0.8rem;color:#64748b;margin-top:3px;">${esc((rec.auto_flag_reasons || []).join(", "))}</div>`
          : '<span class="badge badge-ok">Clean Signal</span>';

        const statusOpts = STATUS_OPTIONS.map(
          ([val, lbl]) =>
            `<option value="${val}" ${rec.review_status === val ? "selected" : ""}>${lbl}</option>`
        ).join("");

        const reasonOpts = REASON_OPTIONS.map(
          ([val, lbl]) =>
            `<option value="${val}" ${rec.reason_tag === val ? "selected" : ""}>${lbl}</option>`
        ).join("");

        return `
          <tr data-event-id="${esc(rec.event_id)}">
            <td>
              <strong>${rec.start_s.toFixed(2)}s – ${rec.end_s.toFixed(2)}s</strong><br/>
              <span style="font-size:0.82rem;color:#64748b;">(${rec.duration_s.toFixed(2)}s)</span><br/>
              <button type="button" class="btn btn-sm" data-jump-time="${rec.start_s}" style="margin-top:5px;">Jump to Clip</button>
            </td>
            <td>
              <span class="badge ${sevCls}">${esc(rec.severity)}</span>
              <div style="font-weight:700;margin-top:4px;">${esc(rec.code)}</div>
              <div style="font-size:0.84rem;color:#475569;">${esc(rec.message)}</div>
            </td>
            <td><strong>${esc(peakTxt)}</strong></td>
            <td>${autoTxt}</td>
            <td>
              <div class="review-controls">
                <select class="fa-status" aria-label="Review status for ${esc(rec.event_id)}">${statusOpts}</select>
                <select class="fa-reason" aria-label="Reason tag for ${esc(rec.event_id)}">${reasonOpts}</select>
                <input type="text" class="fa-note" value="${esc(rec.note || "")}" placeholder="Optional note..." style="min-width:140px;flex:1;" />
                <button type="button" class="btn btn-sm btn-primary fa-save-btn">Save</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    // Bind Jump buttons
    tbody.querySelectorAll("button[data-jump-time]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = parseFloat(btn.getAttribute("data-jump-time")) || 0;
        switchTab("live");
        const videoEl = document.getElementById("trip-video");
        videoEl.currentTime = t;
        const fr = findFrameAtTime(currentTrip.frames, t);
        updateHudForFrame(fr);
      });
    });

    // Bind Save review buttons
    tbody.querySelectorAll(".fa-save-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tr = btn.closest("tr");
        const eventId = tr.getAttribute("data-event-id");
        const reviewStatus = tr.querySelector(".fa-status").value;
        const reasonTag = tr.querySelector(".fa-reason").value;
        const note = tr.querySelector(".fa-note").value;
        const toast = document.getElementById("fa-save-toast");

        btn.disabled = true;
        try {
          const resp = await fetch(`/api/false-alarms/${encodeURIComponent(s.clip_stem)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              event_id: eventId,
              review_status: reviewStatus,
              reason_tag: reasonTag,
              note,
            }),
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.error || "Save failed");

          // Update local state
          const idx = currentTrip.false_alarm_records.findIndex((r) => r.event_id === eventId);
          if (idx >= 0) currentTrip.false_alarm_records[idx] = data.record;
          currentTrip.summary.metrics.false_alarm_summary = data.false_alarm_summary;
          renderSummaryAndTables();
          toast.textContent = `Saved review for ${eventId}: ${reviewStatus}${reasonTag ? " (" + reasonTag + ")" : ""}.`;
        } catch (err) {
          toast.textContent = "Error saving review: " + err.message;
        } finally {
          btn.disabled = false;
        }
      });
    });
  }

  function applyVideoSource(preserveTime) {
    if (!currentTrip) return;
    const videoEl = document.getElementById("trip-video");
    const useOverlay = document.getElementById("toggle-overlay").checked;
    const targetUrl =
      (useOverlay && currentTrip.video_urls.annotated) ||
      currentTrip.video_urls.raw ||
      "";
    const t = preserveTime ? videoEl.currentTime : 0;
    const wasPlaying = !videoEl.paused;
    if (targetUrl) {
      videoEl.src = targetUrl + "?v=" + Date.now();
      videoEl.addEventListener(
        "loadedmetadata",
        () => {
          if (t > 0 && t < videoEl.duration) videoEl.currentTime = t;
          if (wasPlaying) videoEl.play().catch(() => {});
        },
        { once: true }
      );
    }
  }

  async function loadTrip(stem) {
    const statusEl = document.getElementById("run-status");
    statusEl.textContent = `Loading real detector outputs for ${stem}...`;
    const resp = await fetch(`/api/trips/${encodeURIComponent(stem)}`);
    if (!resp.ok) {
      statusEl.textContent = `No processed output yet for ${stem}. Click "Re-Run Detector on Clip".`;
      return;
    }
    currentTrip = await resp.json();
    currentClipMeta = clipsList.find((c) => c.clip_stem === stem) || null;
    lastChimeEventKey = "";
    renderSummaryAndTables();
    applyVideoSource(false);
    if (currentTrip.frames && currentTrip.frames.length) {
      updateHudForFrame(currentTrip.frames[0]);
    }
    statusEl.textContent =
      `Loaded ${currentTrip.frames.length} real telemetry frames from outputs/${stem}_frames.jsonl.`;
  }

  async function loadClipList(selectStem) {
    const resp = await fetch("/api/clips");
    const data = await resp.json();
    clipsList = data.clips || [];

    const selectEl = document.getElementById("clip-select");
    selectEl.innerHTML = clipsList
      .map((c) => {
        const tag =
          c.footage_label === "SIMULATED_SAMPLE_CLIP"
            ? "[SIMULATED SAMPLE]"
            : c.footage_label === "SYNTHETIC_TEST_CLIP"
            ? "[SYNTHETIC TEST]"
            : "[REAL CLIP]";
        return `<option value="${esc(c.clip_stem)}">${esc(c.clip_name)} ${tag}</option>`;
      })
      .join("");

    if (!clipsList.length) {
      document.getElementById("run-status").textContent =
        "No video clips found in samples/ or clips/. Run python -m engine.sample_generator first.";
      return;
    }

    const chosen =
      selectStem && clipsList.some((c) => c.clip_stem === selectStem)
        ? selectStem
        : clipsList[0].clip_stem;
    selectEl.value = chosen;
    await loadTrip(chosen);
  }

  function bindControls() {
    const selectEl = document.getElementById("clip-select");
    const videoEl = document.getElementById("trip-video");
    const rerunBtn = document.getElementById("btn-rerun");
    const jumpWarnBtn = document.getElementById("btn-jump-warn");
    const overlayToggle = document.getElementById("toggle-overlay");
    const printBtn = document.getElementById("btn-print-trip");

    selectEl.addEventListener("change", () => {
      loadTrip(selectEl.value);
    });

    const syncFrame = () => {
      if (!currentTrip || !currentTrip.frames.length) return;
      const fr = findFrameAtTime(currentTrip.frames, videoEl.currentTime || 0);
      updateHudForFrame(fr);
    };

    videoEl.addEventListener("timeupdate", syncFrame);
    videoEl.addEventListener("seeked", syncFrame);

    overlayToggle.addEventListener("change", () => {
      applyVideoSource(true);
    });

    jumpWarnBtn.addEventListener("click", () => {
      if (!currentTrip || !currentTrip.summary.episodes.length) return;
      const nowT = videoEl.currentTime || 0;
      const eps = currentTrip.summary.episodes;
      const nextEp = eps.find((e) => e.start_s > nowT + 0.15) || eps[0];
      videoEl.currentTime = nextEp.start_s;
      syncFrame();
    });

    rerunBtn.addEventListener("click", async () => {
      const clip = clipsList.find((c) => c.clip_stem === selectEl.value);
      if (!clip) return;
      const statusEl = document.getElementById("run-status");
      rerunBtn.disabled = true;
      statusEl.textContent = `Running pixel-level lane & lead-car detector on ${clip.clip_name}...`;
      try {
        const resp = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ clip_rel: clip.clip_rel }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "Detector run failed");
        await loadClipList(clip.clip_stem);
        statusEl.textContent =
          `Detector finished ${clip.clip_name} in ${data.summary.processing_runtime_s}s ` +
          `(${data.summary.metrics.warning_episode_count} warning episodes).`;
      } catch (err) {
        statusEl.textContent = "Error running detector: " + err.message;
      } finally {
        rerunBtn.disabled = false;
      }
    });

    printBtn.addEventListener("click", () => window.print());
  }

  document.addEventListener("DOMContentLoaded", () => {
    initTabs();
    bindControls();
    if (window.TSXFatigue) window.TSXFatigue.init();
    loadClipList().catch((err) => {
      const statusEl = document.getElementById("run-status");
      if (statusEl) statusEl.textContent = "Failed to load clips: " + err.message;
    });
  });
})();
