/* Zero-dependency offline SVG charts for TSX Assist:
   1. Interactive Detector Telemetry Timeline (lane offset + lead-car distance + warning markers)
   2. N1-Pattern 14-Day Pre-Drive Sleep vs. Alertness Chart */

window.TSXCharts = (function () {
  "use strict";

  function esc(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderTelemetryTimeline(container, frames, episodes, thresholds, onSeek) {
    if (!container) return;
    if (!frames || !frames.length) {
      container.innerHTML = '<p style="padding:12px;color:#4b5868;">No detector frames loaded.</p>';
      return;
    }

    const W = 920;
    const H = 250;
    const padL = 54;
    const padR = 18;
    const plotW = W - padL - padR;

    const maxT = Math.max(1, frames[frames.length - 1].timestamp_s || 1);
    const xOf = (t) => padL + (t / maxT) * plotW;

    // Band 1: Lane Offset (-1.0 to +1.0) in y = [24..116]
    const b1Top = 24;
    const b1Bot = 114;
    const yOff = (val) => {
      const clamped = Math.max(-1.0, Math.min(1.0, val));
      return b1Top + ((1.0 - clamped) / 2.0) * (b1Bot - b1Top);
    };

    // Band 2: Lead-Car Distance (0 to 55 m) in y = [142..226]
    const b2Top = 142;
    const b2Bot = 224;
    const maxDist = 55;
    const yDist = (d) => {
      const clamped = Math.max(0, Math.min(maxDist, d));
      return b2Bot - (clamped / maxDist) * (b2Bot - b2Top);
    };

    // Build polyline paths
    let lanePath = "";
    let laneOpen = false;
    let distPath = "";
    let distOpen = false;

    for (let i = 0; i < frames.length; i++) {
      const f = frames[i];
      const x = xOf(f.timestamp_s).toFixed(1);

      if (f.lane_offset !== null && f.lane_offset !== undefined && f.lane_confidence >= 0.35) {
        const y = yOff(f.lane_offset).toFixed(1);
        lanePath += (laneOpen ? " L" : "M") + x + "," + y;
        laneOpen = true;
      } else {
        laneOpen = false;
      }

      if (f.lead_car_detected && f.lead_car_distance_m !== null && f.lead_car_distance_m !== undefined) {
        const y = yDist(f.lead_car_distance_m).toFixed(1);
        distPath += (distOpen ? " L" : "M") + x + "," + y;
        distOpen = true;
      } else {
        distOpen = false;
      }
    }

    // Episode highlight ribbons
    const ribbons = (episodes || [])
      .map((ep) => {
        const x1 = xOf(ep.start_s);
        const x2 = Math.max(x1 + 3, xOf(ep.end_s));
        const fill =
          ep.severity === "WARNING"
            ? "rgba(220,38,38,0.18)"
            : ep.severity === "CAUTION"
            ? "rgba(217,119,6,0.16)"
            : "rgba(29,78,216,0.12)";
        const top = ep.category === "following" ? b2Top : b1Top;
        const height = ep.category === "following" ? b2Bot - b2Top : b1Bot - b1Top;
        return `<rect x="${x1.toFixed(1)}" y="${top}" width="${(x2 - x1).toFixed(1)}" height="${height}" fill="${fill}">
          <title>${esc(ep.code)} (${ep.start_s}s-${ep.end_s}s)</title>
        </rect>`;
      })
      .join("");

    // Time ticks
    const tickCount = 6;
    let ticks = "";
    for (let i = 0; i <= tickCount; i++) {
      const t = (maxT * i) / tickCount;
      const x = xOf(t);
      ticks += `<line x1="${x.toFixed(1)}" y1="${b1Top}" x2="${x.toFixed(1)}" y2="${b2Bot}" stroke="#e2e8f0" stroke-width="1" />`;
      ticks += `<text x="${x.toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="#475569">${t.toFixed(1)}s</text>`;
    }

    const driftT = (thresholds && thresholds.lane_drift_enter) || 0.36;
    const depT = (thresholds && thresholds.lane_departure_enter) || 0.54;
    const fcwT = (thresholds && thresholds.fcw_distance_m) || 15.5;
    const followT = (thresholds && thresholds.following_caution_m) || 28.0;

    container.innerHTML = `
      <svg id="telemetry-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Detector telemetry timeline for lane offset and lead-car distance" style="cursor:pointer;">
        ${ticks}
        ${ribbons}

        <!-- Band 1: Lane Offset -->
        <text x="${padL}" y="15" font-size="12" font-weight="700" fill="#0f172a">Lane Offset (-1 Left / 0 Center / +1 Right) — Click timeline to seek</text>
        <rect x="${padL}" y="${b1Top}" width="${plotW}" height="${b1Bot - b1Top}" fill="none" stroke="#cbd5e1" />
        <line x1="${padL}" y1="${yOff(0).toFixed(1)}" x2="${W - padR}" y2="${yOff(0).toFixed(1)}" stroke="#94a3b8" stroke-dasharray="3,3" />
        <line x1="${padL}" y1="${yOff(driftT).toFixed(1)}" x2="${W - padR}" y2="${yOff(driftT).toFixed(1)}" stroke="#d97706" stroke-dasharray="4,4" stroke-opacity="0.7" />
        <line x1="${padL}" y1="${yOff(-driftT).toFixed(1)}" x2="${W - padR}" y2="${yOff(-driftT).toFixed(1)}" stroke="#d97706" stroke-dasharray="4,4" stroke-opacity="0.7" />
        <line x1="${padL}" y1="${yOff(depT).toFixed(1)}" x2="${W - padR}" y2="${yOff(depT).toFixed(1)}" stroke="#dc2626" stroke-dasharray="4,4" stroke-opacity="0.7" />
        <line x1="${padL}" y1="${yOff(-depT).toFixed(1)}" x2="${W - padR}" y2="${yOff(-depT).toFixed(1)}" stroke="#dc2626" stroke-dasharray="4,4" stroke-opacity="0.7" />
        <text x="${padL - 6}" y="${b1Top + 9}" text-anchor="end" font-size="10" fill="#64748b">+1.0</text>
        <text x="${padL - 6}" y="${yOff(0) + 3}" text-anchor="end" font-size="10" fill="#64748b">0.0</text>
        <text x="${padL - 6}" y="${b1Bot}" text-anchor="end" font-size="10" fill="#64748b">-1.0</text>
        ${lanePath ? `<path d="${lanePath}" fill="none" stroke="#0f766e" stroke-width="2.2" />` : ""}

        <!-- Band 2: Lead-Car Distance -->
        <text x="${padL}" y="134" font-size="12" font-weight="700" fill="#0f172a">Lead-Car Distance (m) — Amber: ${followT}m caution | Red: ${fcwT}m FCW</text>
        <rect x="${padL}" y="${b2Top}" width="${plotW}" height="${b2Bot - b2Top}" fill="none" stroke="#cbd5e1" />
        <line x1="${padL}" y1="${yDist(followT).toFixed(1)}" x2="${W - padR}" y2="${yDist(followT).toFixed(1)}" stroke="#d97706" stroke-dasharray="4,4" stroke-opacity="0.75" />
        <line x1="${padL}" y1="${yDist(fcwT).toFixed(1)}" x2="${W - padR}" y2="${yDist(fcwT).toFixed(1)}" stroke="#dc2626" stroke-dasharray="4,4" stroke-opacity="0.8" />
        <text x="${padL - 6}" y="${b2Top + 9}" text-anchor="end" font-size="10" fill="#64748b">55m</text>
        <text x="${padL - 6}" y="${yDist(followT) + 3}" text-anchor="end" font-size="10" fill="#b45309">${followT}m</text>
        <text x="${padL - 6}" y="${yDist(fcwT) + 3}" text-anchor="end" font-size="10" fill="#b91c1c">${fcwT}m</text>
        <text x="${padL - 6}" y="${b2Bot}" text-anchor="end" font-size="10" fill="#64748b">0m</text>
        ${distPath ? `<path d="${distPath}" fill="none" stroke="#1d4ed8" stroke-width="2.3" />` : ""}

        <!-- Live playhead cursor -->
        <line id="telemetry-playhead" x1="${padL}" y1="${b1Top}" x2="${padL}" y2="${b2Bot}" stroke="#0f172a" stroke-width="2" />
      </svg>
    `;

    const svg = container.querySelector("#telemetry-svg");
    if (svg && typeof onSeek === "function") {
      svg.addEventListener("click", (ev) => {
        const rect = svg.getBoundingClientRect();
        const relX = ((ev.clientX - rect.left) / rect.width) * W;
        const clamped = Math.max(padL, Math.min(W - padR, relX));
        const targetT = ((clamped - padL) / plotW) * maxT;
        onSeek(targetT);
      });
    }
  }

  function updatePlayhead(container, timestampS, maxT) {
    if (!container) return;
    const line = container.querySelector("#telemetry-playhead");
    if (!line || !maxT) return;
    const W = 920;
    const padL = 54;
    const padR = 18;
    const plotW = W - padL - padR;
    const x = padL + (Math.max(0, Math.min(maxT, timestampS)) / maxT) * plotW;
    line.setAttribute("x1", x.toFixed(1));
    line.setAttribute("x2", x.toFixed(1));
  }

  function renderFatigueChart(container, entries) {
    if (!container) return;
    const recent = (entries || []).slice(0, 14).reverse();
    if (!recent.length) {
      container.innerHTML =
        '<p style="padding:14px;color:#4b5868;margin:0;">Save your first pre-drive check-in to see your local Sleep vs. Alertness trend.</p>';
      return;
    }

    const W = 560;
    const H = 200;
    const padL = 42;
    const padR = 18;
    const padT = 26;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const xOf = (idx) =>
      recent.length === 1 ? padL + plotW / 2 : padL + (idx / (recent.length - 1)) * plotW;
    const yOf = (v) => padT + plotH - (Math.max(0, Math.min(10, v)) / 10) * plotH;

    let sleepPts = "";
    let alertPts = "";
    let dots = "";
    let xLabels = "";

    recent.forEach((e, idx) => {
      const x = xOf(idx);
      const ys = yOf(e.sleepHours);
      const ya = yOf(e.alertness);
      sleepPts += (idx === 0 ? "M" : " L") + x.toFixed(1) + "," + ys.toFixed(1);
      alertPts += (idx === 0 ? "M" : " L") + x.toFixed(1) + "," + ya.toFixed(1);
      dots += `<circle cx="${x.toFixed(1)}" cy="${ys.toFixed(1)}" r="4" fill="#1d4ed8"><title>${esc(e.date)}: ${e.sleepHours}h sleep</title></circle>`;
      dots += `<circle cx="${x.toFixed(1)}" cy="${ya.toFixed(1)}" r="4" fill="#0f766e"><title>${esc(e.date)}: ${e.alertness}/10 alertness</title></circle>`;
      if (recent.length <= 7 || idx % 2 === 0 || idx === recent.length - 1) {
        const shortDate = (e.date || "").slice(5, 10);
        xLabels += `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="10" fill="#475569">${esc(shortDate)}</text>`;
      }
    });

    let grid = "";
    [0, 5, 10].forEach((v) => {
      const y = yOf(v);
      grid += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#e2e8f0" />`;
      grid += `<text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="10" fill="#64748b">${v}</text>`;
    });

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Sleep hours versus self-reported alertness trend">
        <text x="${padL}" y="15" font-size="11" font-weight="700" fill="#0f172a">
          <tspan fill="#1d4ed8">● Sleep (hrs)</tspan>
          <tspan dx="12" fill="#0f766e">● Alertness (1-10)</tspan>
        </text>
        ${grid}
        ${recent.length > 1 ? `<path d="${sleepPts}" fill="none" stroke="#1d4ed8" stroke-width="2.2" />` : ""}
        ${recent.length > 1 ? `<path d="${alertPts}" fill="none" stroke="#0f766e" stroke-width="2.2" />` : ""}
        ${dots}
        ${xLabels}
      </svg>
    `;
  }

  return {
    renderTelemetryTimeline,
    updatePlayhead,
    renderFatigueChart,
  };
})();
