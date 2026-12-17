/* N1 Zero-Dependency Responsive SVG Charts
 * Designed for high contrast, calm readability for 50+ users, and crisp PDF printing.
 */

(function (global) {
  function esc(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function shortDate(iso) {
    if (!iso || iso.length < 10) return iso || '';
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const m = parseInt(iso.slice(5, 7), 10) - 1;
    const d = parseInt(iso.slice(8, 10), 10);
    return `${months[m] || ''} ${d}`;
  }

  function emptyBox(container, msg) {
    container.innerHTML = `<div class="chart-empty">${esc(msg)}</div>`;
  }

  function renderWeightChart(container, checkins, compact) {
    const pts = (checkins || [])
      .filter(c => Number.isFinite(Number(c.weight)))
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date));

    if (!pts.length) {
      emptyBox(container, 'Log at least one weight check-in to see your trend.');
      return;
    }

    const W = compact ? 640 : 760;
    const H = compact ? 155 : 270;
    const pad = compact
      ? { top: 22, right: 34, bottom: 26, left: 48 }
      : { top: 30, right: 44, bottom: 38, left: 58 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const weights = pts.map(p => Number(p.weight));
    const minRaw = Math.min(...weights);
    const maxRaw = Math.max(...weights);
    const span = Math.max(2, maxRaw - minRaw);
    const minY = Math.floor((minRaw - span * 0.12) * 10) / 10;
    const maxY = Math.ceil((maxRaw + span * 0.12) * 10) / 10;

    const xAt = (i) => pts.length === 1 ? pad.left + plotW / 2 : pad.left + (i / (pts.length - 1)) * plotW;
    const yAt = (v) => pad.top + (1 - (v - minY) / Math.max(0.1, maxY - minY)) * plotH;

    const gridLines = [];
    const ticks = compact ? 3 : 4;
    for (let t = 0; t <= ticks; t++) {
      const val = minY + ((maxY - minY) * t) / ticks;
      const y = yAt(val);
      gridLines.push(
        `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="#dde4e2" stroke-width="1"/>` +
        `<text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#4b5d66">${val.toFixed(1)}</text>`
      );
    }

    const coords = pts.map((p, i) => ({ x: xAt(i), y: yAt(Number(p.weight)), p }));
    const polyPts = coords.map(c => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
    const areaPts = `${coords[0].x.toFixed(1)},${(pad.top + plotH).toFixed(1)} ${polyPts} ${coords[coords.length - 1].x.toFixed(1)},${(pad.top + plotH).toFixed(1)}`;

    const first = coords[0];
    const last = coords[coords.length - 1];

    // X-axis date labels (first, middle, last)
    const labelIdx = pts.length <= 2
      ? pts.map((_, i) => i)
      : Array.from(new Set([0, Math.floor((pts.length - 1) / 3), Math.floor(((pts.length - 1) * 2) / 3), pts.length - 1]));

    const xLabels = labelIdx.map(i => {
      const c = coords[i];
      return `<text x="${c.x.toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="11" fill="#4b5d66">${esc(shortDate(c.p.date))}</text>`;
    }).join('');

    const dots = coords.map((c, i) => {
      const isEnd = i === 0 || i === coords.length - 1;
      const r = isEnd ? 5 : (pts.length > 25 ? 2.5 : 3.5);
      return `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="${r}" fill="${isEnd ? '#1a5c61' : '#ffffff'}" stroke="#1a5c61" stroke-width="2"><title>${esc(c.p.date)}: ${Number(c.p.weight).toFixed(1)} lb</title></circle>`;
    }).join('');

    const callouts = `
      <text x="${Math.min(W - pad.right - 20, Math.max(pad.left + 26, first.x)).toFixed(1)}" y="${Math.max(15, first.y - 10).toFixed(1)}" text-anchor="middle" font-size="12" font-weight="700" fill="#182328">${Number(first.p.weight).toFixed(1)} lb</text>
      ${pts.length > 1 ? `<text x="${Math.min(W - pad.right - 20, last.x).toFixed(1)}" y="${Math.max(15, last.y - 10).toFixed(1)}" text-anchor="middle" font-size="12" font-weight="800" fill="#1a5c61">${Number(last.p.weight).toFixed(1)} lb</text>` : ''}
    `;

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <defs>
          <linearGradient id="n1WeightGrad-${compact ? 'c' : 'f'}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#1a5c61" stop-opacity="0.22"/>
            <stop offset="100%" stop-color="#1a5c61" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        ${gridLines.join('')}
        ${pts.length > 1 ? `<polygon points="${areaPts}" fill="url(#n1WeightGrad-${compact ? 'c' : 'f'})"/>` : ''}
        ${pts.length > 1 ? `<polyline points="${polyPts}" fill="none" stroke="#1a5c61" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${dots}
        ${callouts}
        ${xLabels}
      </svg>
    `;
  }

  function renderSleepEnergyChart(container, checkins) {
    const pts = (checkins || [])
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date))
      .slice(-30);

    if (!pts.length) {
      emptyBox(container, 'Add check-ins to compare sleep hours and daily energy.');
      return;
    }

    const W = 540;
    const H = 260;
    const pad = { top: 34, right: 26, bottom: 38, left: 42 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const minY = 0;
    const maxY = 10;
    const xAt = (i) => pts.length === 1 ? pad.left + plotW / 2 : pad.left + (i / (pts.length - 1)) * plotW;
    const yAt = (v) => pad.top + (1 - Math.max(0, Math.min(10, v)) / (maxY - minY)) * plotH;

    let grid = '';
    for (let v = 0; v <= 10; v += 2) {
      const y = yAt(v);
      grid += `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="#dde4e2" stroke-width="1"/>`;
      grid += `<text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#4b5d66">${v}</text>`;
    }

    const sleepLine = pts.map((p, i) => `${xAt(i).toFixed(1)},${yAt(Number(p.sleepHours) || 0).toFixed(1)}`).join(' ');
    const energyLine = pts.map((p, i) => `${xAt(i).toFixed(1)},${yAt(Number(p.energy) || 0).toFixed(1)}`).join(' ');

    const dots = pts.map((p, i) => {
      const x = xAt(i);
      const sy = yAt(Number(p.sleepHours) || 0);
      const ey = yAt(Number(p.energy) || 0);
      return `
        <circle cx="${x.toFixed(1)}" cy="${sy.toFixed(1)}" r="3.2" fill="#1a5c61"><title>${esc(p.date)} Sleep: ${p.sleepHours} h</title></circle>
        <circle cx="${x.toFixed(1)}" cy="${ey.toFixed(1)}" r="3.2" fill="#b5652d"><title>${esc(p.date)} Energy: ${p.energy}/10</title></circle>
      `;
    }).join('');

    const idxs = pts.length <= 2 ? pts.map((_, i) => i) : Array.from(new Set([0, Math.floor((pts.length - 1) / 2), pts.length - 1]));
    const xLabels = idxs.map(i => `<text x="${xAt(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="11" fill="#4b5d66">${esc(shortDate(pts[i].date))}</text>`).join('');

    const legend = `
      <circle cx="${pad.left + 6}" cy="14" r="5" fill="#1a5c61"/>
      <text x="${pad.left + 16}" y="18" font-size="12" font-weight="700" fill="#1a5c61">Sleep (hrs)</text>
      <circle cx="${pad.left + 112}" cy="14" r="5" fill="#b5652d"/>
      <text x="${pad.left + 122}" y="18" font-size="12" font-weight="700" fill="#b5652d">Energy (1–10)</text>
    `;

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        ${legend}
        ${grid}
        ${pts.length > 1 ? `<polyline points="${sleepLine}" fill="none" stroke="#1a5c61" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${pts.length > 1 ? `<polyline points="${energyLine}" fill="none" stroke="#b5652d" stroke-width="2.8" stroke-dasharray="6 3" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${dots}
        ${xLabels}
      </svg>
    `;
  }

  function renderAdherenceChart(container, dailyStats) {
    if (!dailyStats || !dailyStats.length) {
      emptyBox(container, 'Add routine items and check them off to track daily adherence %.');
      return;
    }

    const W = 540;
    const H = 260;
    const pad = { top: 26, right: 16, bottom: 40, left: 44 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    let grid = '';
    [0, 50, 100].forEach(pct => {
      const y = pad.top + (1 - pct / 100) * plotH;
      grid += `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="#dde4e2" stroke-width="1"/>`;
      grid += `<text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#4b5d66">${pct}%</text>`;
    });

    const step = plotW / dailyStats.length;
    const barW = Math.max(12, Math.min(28, step * 0.64));

    const bars = dailyStats.map((d, i) => {
      const pct = Math.max(0, Math.min(100, d.pct));
      const bh = (pct / 100) * plotH;
      const x = pad.left + i * step + (step - barW) / 2;
      const y = pad.top + plotH - bh;
      const fill = pct >= 80 ? '#1a5c61' : pct >= 50 ? '#b5652d' : '#a63232';
      const showLbl = i === 0 || i === dailyStats.length - 1 || i % 3 === 0;
      return `
        <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, bh).toFixed(1)}" rx="5" fill="${fill}">
          <title>${esc(d.date)}: ${pct}% (${d.done}/${d.total})</title>
        </rect>
        <text x="${(x + barW / 2).toFixed(1)}" y="${Math.max(14, y - 5).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="700" fill="#182328">${pct}%</text>
        ${showLbl ? `<text x="${(x + barW / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="10.5" fill="#4b5d66">${esc(shortDate(d.date))}</text>` : ''}
      `;
    }).join('');

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        ${grid}
        ${bars}
      </svg>
    `;
  }

  function renderLabTrendChart(container, entries, markerName) {
    const pts = (entries || [])
      .filter(l => l.name === markerName && Number.isFinite(Number(l.value)))
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date));

    if (!pts.length) {
      emptyBox(container, 'Enter lab results to display your personal marker trend.');
      return;
    }

    const unit = pts[pts.length - 1].unit || '';
    const W = 540;
    const H = 250;
    const pad = { top: 34, right: 34, bottom: 38, left: 54 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const vals = pts.map(p => Number(p.value));
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const span = Math.max(1, maxV - minV);
    const lo = Math.max(0, minV - span * 0.2);
    const hi = maxV + span * 0.2;

    const xAt = (i) => pts.length === 1 ? pad.left + plotW / 2 : pad.left + (i / (pts.length - 1)) * plotW;
    const yAt = (v) => pad.top + (1 - (v - lo) / Math.max(0.1, hi - lo)) * plotH;

    let grid = '';
    for (let t = 0; t <= 3; t++) {
      const v = lo + ((hi - lo) * t) / 3;
      const y = yAt(v);
      grid += `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="#dde4e2" stroke-width="1"/>`;
      grid += `<text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#4b5d66">${Number(v.toFixed(1))}</text>`;
    }

    const linePts = pts.map((p, i) => `${xAt(i).toFixed(1)},${yAt(Number(p.value)).toFixed(1)}`).join(' ');
    const dots = pts.map((p, i) => {
      const x = xAt(i);
      const y = yAt(Number(p.value));
      return `
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5" fill="#ffffff" stroke="#1a5c61" stroke-width="3">
          <title>${esc(p.date)}: ${p.value} ${esc(unit)}</title>
        </circle>
        <text x="${x.toFixed(1)}" y="${Math.max(16, y - 11).toFixed(1)}" text-anchor="middle" font-size="12" font-weight="700" fill="#182328">${p.value}</text>
        <text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#4b5d66">${esc(shortDate(p.date))}</text>
      `;
    }).join('');

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <text x="${pad.left}" y="16" font-size="12" font-weight="700" fill="#1a5c61">${esc(markerName)}${unit ? ` (${esc(unit)})` : ''}</text>
        ${grid}
        ${pts.length > 1 ? `<polyline points="${linePts}" fill="none" stroke="#1a5c61" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${dots}
      </svg>
    `;
  }

  global.N1Charts = {
    renderWeightChart,
    renderSleepEnergyChart,
    renderAdherenceChart,
    renderLabTrendChart
  };
})(window);
