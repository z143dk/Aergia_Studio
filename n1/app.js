/* N1 — Track your rebuild | Application Logic (Local-First)
 * Brand: I am Daniel / Aergia Studio
 * Privacy: All data persists strictly in browser localStorage; export only by explicit user action.
 */

(function () {
  const KEY_MODE = 'n1_mode_v1';
  const KEY_DEMO = 'n1_demo_data_v1';
  const KEY_PERSONAL = 'n1_personal_data_v1';

  let currentMode = 'demo';
  let state = null;
  let activeView = 'landing';
  let weightRange = 'all';
  let selectedLabMarker = '';

  function todayISO() {
    return window.N1Demo.isoDateOffset(0);
  }

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function storageKeyFor(mode) {
    return mode === 'demo' ? KEY_DEMO : KEY_PERSONAL;
  }

  function loadModeState(mode) {
    const key = storageKeyFor(mode);
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.checkins)) {
          return {
            checkins: parsed.checkins || [],
            routineItems: parsed.routineItems || [],
            routineChecks: parsed.routineChecks || {},
            symptoms: parsed.symptoms || [],
            labs: parsed.labs || []
          };
        }
      }
    } catch (_) {
      // Fallback to fresh seed if localStorage is corrupted
    }
    const fresh = mode === 'demo' ? window.N1Demo.buildDemoData() : window.N1Demo.buildEmptyData();
    saveModeState(mode, fresh);
    return fresh;
  }

  function saveModeState(mode, data) {
    try {
      localStorage.setItem(storageKeyFor(mode), JSON.stringify(data));
    } catch (_) {
      // Ignore storage quota errors cleanly
    }
  }

  function saveState() {
    saveModeState(currentMode, state);
  }

  function showToast(msg) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      el.hidden = true;
    }, 2800);
  }

  // --- Analytics Helpers ---
  function computeStreak(checkins) {
    const dateSet = new Set((checkins || []).map(c => c.date));
    if (!dateSet.size) return 0;

    // Count consecutive days ending at today (or yesterday if today not logged yet)
    let offset = dateSet.has(todayISO()) ? 0 : 1;
    let streak = 0;
    while (dateSet.has(window.N1Demo.isoDateOffset(offset))) {
      streak++;
      offset++;
    }
    return streak;
  }

  function getSortedCheckinsDesc() {
    return state.checkins.slice().sort((a, b) => b.date.localeCompare(a.date));
  }

  function getSortedCheckinsAsc() {
    return state.checkins.slice().sort((a, b) => a.date.localeCompare(b.date));
  }

  function getDailyAdherence(days) {
    const total = state.routineItems.length;
    if (!total) return [];
    const validIds = new Set(state.routineItems.map(i => i.id));
    const list = [];
    for (let i = days - 1; i >= 0; i--) {
      const date = window.N1Demo.isoDateOffset(i);
      const checked = (state.routineChecks[date] || []).filter(id => validIds.has(id));
      const pct = Math.round((checked.length / total) * 100);
      list.push({ date, done: checked.length, total, pct });
    }
    return list;
  }

  function avg(nums) {
    if (!nums.length) return null;
    return nums.reduce((a, b) => a + b, 0) / nums.length;
  }

  // --- Mode & Navigation ---
  function setMode(mode) {
    currentMode = mode === 'personal' ? 'personal' : 'demo';
    try {
      localStorage.setItem(KEY_MODE, currentMode);
    } catch (_) {}
    state = loadModeState(currentMode);
    selectedLabMarker = '';
    renderAll();
  }

  function navigateTo(view) {
    activeView = view;
    document.querySelectorAll('.view').forEach(sec => {
      sec.classList.toggle('active', sec.id === `view-${view}`);
    });
    document.querySelectorAll('[data-nav]').forEach(btn => {
      if (btn.classList.contains('nav-link') || btn.classList.contains('mnav-btn')) {
        btn.classList.toggle('active', btn.getAttribute('data-nav') === view);
      }
    });
    window.scrollTo({ top: 0, behavior: 'smooth' });
    renderAll();
  }

  function renderModeChrome() {
    const pill = document.getElementById('mode-toggle-btn');
    const pillLabel = document.getElementById('mode-toggle-label');
    const banner = document.getElementById('mode-banner');
    const bannerText = document.getElementById('mode-banner-text');
    const switchBtn = document.getElementById('banner-switch-btn');
    const resetBtn = document.getElementById('banner-reset-demo-btn');

    const isDemo = currentMode === 'demo';
    pill.classList.toggle('is-demo', isDemo);
    pill.classList.toggle('is-personal', !isDemo);
    pillLabel.textContent = isDemo ? 'Demo Mode' : 'My Local Log';

    banner.classList.toggle('is-demo', isDemo);
    if (isDemo) {
      bannerText.innerHTML = '<strong>Demo Mode active:</strong> Viewing sanitized 362.3 lb &rarr; 283.2 lb rebuild journey. All changes stay local on this device.';
      switchBtn.textContent = 'Switch to My Blank Log';
      resetBtn.hidden = false;
    } else {
      bannerText.innerHTML = '<strong>My Local Log:</strong> Your personal data stays strictly in this browser. Export happens only when you choose it.';
      switchBtn.textContent = 'View Demo Journey (362 → 283 lb)';
      resetBtn.hidden = true;
    }
  }

  // --- 1. Render Landing KPIs ---
  function renderLanding() {
    const desc = getSortedCheckinsDesc();
    const asc = getSortedCheckinsAsc();
    const streak = computeStreak(state.checkins);

    const kpiWeight = document.getElementById('kpi-weight');
    const kpiWeightDelta = document.getElementById('kpi-weight-delta');
    const kpiStreak = document.getElementById('kpi-streak');
    const kpiCount = document.getElementById('kpi-checkin-count');
    const kpiSleep = document.getElementById('kpi-sleep');
    const kpiEnergy = document.getElementById('kpi-energy');
    const kpiAdh = document.getElementById('kpi-adherence');
    const kpiAdhSub = document.getElementById('kpi-adherence-sub');

    if (desc.length) {
      const latest = Number(desc[0].weight);
      const first = Number(asc[0].weight);
      const diff = latest - first;
      kpiWeight.textContent = `${latest.toFixed(1)} lb`;
      kpiWeightDelta.textContent = desc.length > 1
        ? `${diff <= 0 ? '−' : '+'}${Math.abs(diff).toFixed(1)} lb since ${asc[0].date}`
        : `Logged ${desc[0].date}`;
    } else {
      kpiWeight.textContent = '—';
      kpiWeightDelta.textContent = 'No check-ins yet';
    }

    kpiStreak.textContent = `${streak} ${streak === 1 ? 'day' : 'days'}`;
    kpiCount.textContent = `${state.checkins.length} total check-ins`;

    const last7 = desc.slice(0, 7);
    const avgSleep = avg(last7.map(c => Number(c.sleepHours)).filter(Number.isFinite));
    const avgEnergy = avg(last7.map(c => Number(c.energy)).filter(Number.isFinite));
    kpiSleep.textContent = avgSleep !== null ? `${avgSleep.toFixed(1)} hrs` : '—';
    kpiEnergy.textContent = avgEnergy !== null ? `Avg energy: ${avgEnergy.toFixed(1)} / 10` : 'Avg energy: —';

    const totalItems = state.routineItems.length;
    if (totalItems) {
      const validIds = new Set(state.routineItems.map(i => i.id));
      const todayDone = (state.routineChecks[todayISO()] || []).filter(id => validIds.has(id)).length;
      const pct = Math.round((todayDone / totalItems) * 100);
      kpiAdh.textContent = `${pct}%`;
      kpiAdhSub.textContent = `${todayDone} of ${totalItems} habits today`;
    } else {
      kpiAdh.textContent = '—';
      kpiAdhSub.textContent = 'Add habits in Routine';
    }
  }

  // --- 2. Render Check-In View ---
  function renderCheckinView() {
    const streak = computeStreak(state.checkins);
    document.getElementById('checkin-streak-value').textContent = `${streak} ${streak === 1 ? 'day' : 'days'}`;
    document.getElementById('checkin-total-pill').textContent = `${state.checkins.length} ${state.checkins.length === 1 ? 'entry' : 'entries'}`;

    const listEl = document.getElementById('checkin-list');
    const sorted = getSortedCheckinsDesc();

    if (!sorted.length) {
      listEl.innerHTML = '<div class="chart-empty">No check-ins saved yet. Use the form to record your first day.</div>';
      return;
    }

    listEl.innerHTML = sorted.slice(0, 35).map(c => `
      <div class="entry-item">
        <div class="entry-top">
          <span class="entry-date">${esc(c.date)}</span>
          <button type="button" class="btn-small danger" data-del-checkin="${esc(c.id)}">Remove</button>
        </div>
        <div class="entry-metrics">
          <span class="metric-chip">Weight: ${Number(c.weight).toFixed(1)} lb</span>
          <span class="metric-chip">Sleep: ${c.sleepHours}h (Q ${c.sleepQuality}/10)</span>
          <span class="metric-chip">Energy: ${c.energy}/10</span>
          <span class="metric-chip">Pain: ${c.pain}/10</span>
          <span class="metric-chip">Mood: ${c.mood}/10</span>
        </div>
        ${c.notes ? `<p class="entry-note">${esc(c.notes)}</p>` : ''}
      </div>
    `).join('');
  }

  // --- 3. Render Routine Builder View ---
  function renderRoutineView() {
    const dateInput = document.getElementById('routine-date');
    const selectedDate = dateInput.value || todayISO();
    const validIds = new Set(state.routineItems.map(i => i.id));
    const checkedSet = new Set((state.routineChecks[selectedDate] || []).filter(id => validIds.has(id)));

    const total = state.routineItems.length;
    const done = checkedSet.size;
    const pct = total ? Math.round((done / total) * 100) : 0;

    document.getElementById('routine-progress-label').textContent = `${selectedDate === todayISO() ? "Today's" : selectedDate} Progress (${done}/${total})`;
    document.getElementById('routine-progress-pct').textContent = `${pct}%`;
    document.getElementById('routine-progress-fill').style.width = `${pct}%`;
    document.getElementById('routine-progress-bar').setAttribute('aria-valuenow', String(pct));

    const clustersEl = document.getElementById('routine-clusters');
    const clusterNames = ['Morning', 'Afternoon', 'Night'];

    clustersEl.innerHTML = clusterNames.map(cluster => {
      const items = state.routineItems
        .filter(it => it.cluster === cluster)
        .sort((a, b) => (a.time || '').localeCompare(b.time || ''));

      const clusterDone = items.filter(it => checkedSet.has(it.id)).length;
      const bodyHtml = items.length
        ? items.map(it => {
            const isChecked = checkedSet.has(it.id);
            return `
              <div class="routine-item ${isChecked ? 'checked' : ''}">
                <input type="checkbox" class="routine-check" id="chk-${esc(it.id)}" data-toggle-routine="${esc(it.id)}" ${isChecked ? 'checked' : ''}>
                <label class="routine-info" for="chk-${esc(it.id)}">
                  <span class="routine-name">${esc(it.name)}</span>
                  <span class="routine-meta">${esc(it.dose)} &middot; ${esc(it.time || 'Anytime')}</span>
                </label>
                <button type="button" class="btn-small danger" data-del-routine="${esc(it.id)}" aria-label="Remove ${esc(it.name)}">Remove</button>
              </div>
            `;
          }).join('')
        : '<div class="chart-empty">No items in this cluster yet.</div>';

      return `
        <div class="card cluster-card">
          <h3><span>${cluster}</span><span class="pill-count">${clusterDone}/${items.length}</span></h3>
          ${bodyHtml}
        </div>
      `;
    }).join('');
  }

  // --- 4. Render Symptom Log View ---
  function renderSymptomsView() {
    document.getElementById('symptom-total-pill').textContent = `${state.symptoms.length} ${state.symptoms.length === 1 ? 'entry' : 'entries'}`;
    const listEl = document.getElementById('symptom-list');
    const sorted = state.symptoms.slice().sort((a, b) => b.start.localeCompare(a.start));

    if (!sorted.length) {
      listEl.innerHTML = '<div class="chart-empty">No symptoms logged yet. Record symptoms whenever you want context for your doctor.</div>';
      return;
    }

    listEl.innerHTML = sorted.map(s => {
      const sev = Number(s.severity);
      const sevClass = sev <= 3 ? 'sev-low' : sev <= 6 ? 'sev-mid' : 'sev-high';
      const spanText = s.end ? `${esc(s.start)} → ${esc(s.end)}` : `${esc(s.start)} → Ongoing`;
      return `
        <div class="entry-item">
          <div class="entry-top">
            <div>
              <span class="entry-date">${esc(s.name)}</span>
              <span class="severity-badge ${sevClass}">Severity ${sev}/10</span>
            </div>
            <button type="button" class="btn-small danger" data-del-symptom="${esc(s.id)}">Remove</button>
          </div>
          <div class="entry-metrics">
            <span class="metric-chip">${spanText}</span>
          </div>
          ${s.notes ? `<p class="entry-note">${esc(s.notes)}</p>` : ''}
        </div>
      `;
    }).join('');
  }

  // --- 5. Render Labs View ---
  function renderLabsView() {
    document.getElementById('lab-total-pill').textContent = `${state.labs.length} ${state.labs.length === 1 ? 'entry' : 'entries'}`;
    const markers = Array.from(new Set(state.labs.map(l => l.name))).sort();
    const selectEl = document.getElementById('lab-chart-select');

    if (!markers.length) {
      selectEl.innerHTML = '<option value="">No markers yet</option>';
      selectedLabMarker = '';
    } else {
      if (!selectedLabMarker || !markers.includes(selectedLabMarker)) {
        selectedLabMarker = markers[0];
      }
      selectEl.innerHTML = markers
        .map(m => `<option value="${esc(m)}" ${m === selectedLabMarker ? 'selected' : ''}>${esc(m)}</option>`)
        .join('');
    }

    window.N1Charts.renderLabTrendChart(
      document.getElementById('lab-trend-chart'),
      state.labs,
      selectedLabMarker
    );

    const tbody = document.getElementById('lab-table-body');
    const sorted = state.labs.slice().sort((a, b) => b.date.localeCompare(a.date));
    if (!sorted.length) {
      tbody.innerHTML = '<tr><td colspan="5">No lab entries recorded yet.</td></tr>';
      return;
    }

    tbody.innerHTML = sorted.map(l => `
      <tr>
        <td>${esc(l.date)}</td>
        <td><strong>${esc(l.name)}</strong></td>
        <td>${esc(l.value)}</td>
        <td>${esc(l.unit)}</td>
        <td><button type="button" class="btn-small danger" data-del-lab="${esc(l.id)}">Remove</button></td>
      </tr>
    `).join('');
  }

  // --- 6. Render Charts View ---
  function renderChartsView() {
    const asc = getSortedCheckinsAsc();
    let filtered = asc;
    if (weightRange !== 'all') {
      const cutoff = window.N1Demo.isoDateOffset(Number(weightRange));
      filtered = asc.filter(c => c.date >= cutoff);
    }

    const badge = document.getElementById('weight-chart-badge');
    const caption = document.getElementById('weight-chart-caption');
    if (filtered.length >= 2) {
      const startW = Number(filtered[0].weight);
      const endW = Number(filtered[filtered.length - 1].weight);
      const delta = endW - startW;
      badge.textContent = `${delta <= 0 ? '−' : '+'}${Math.abs(delta).toFixed(1)} lb`;
      caption.textContent = `${filtered[0].date} (${startW.toFixed(1)} lb) → ${filtered[filtered.length - 1].date} (${endW.toFixed(1)} lb)`;
    } else if (filtered.length === 1) {
      badge.textContent = `${Number(filtered[0].weight).toFixed(1)} lb`;
      caption.textContent = `1 entry on ${filtered[0].date}`;
    } else {
      badge.textContent = '—';
      caption.textContent = 'No weight check-ins in selected range';
    }

    window.N1Charts.renderWeightChart(document.getElementById('chart-weight'), filtered, false);
    window.N1Charts.renderSleepEnergyChart(document.getElementById('chart-sleep-energy'), asc);

    const adherence14 = getDailyAdherence(14);
    const avgAdh = adherence14.length ? Math.round(avg(adherence14.map(d => d.pct))) : null;
    document.getElementById('adherence-avg-badge').textContent = avgAdh !== null ? `${avgAdh}% avg` : '—';
    window.N1Charts.renderAdherenceChart(document.getElementById('chart-adherence'), adherence14);
  }

  // --- 7. Render Doctor Export View (Last 30 Days, 1-Page Print/PDF) ---
  function renderDoctorExport() {
    const start30 = window.N1Demo.isoDateOffset(29);
    const end30 = todayISO();
    document.getElementById('doc-period').textContent = `30-Day Window: ${start30} through ${end30}`;
    document.getElementById('doc-generated-date').textContent = end30;

    const last30 = getSortedCheckinsAsc().filter(c => c.date >= start30);
    const kpiWrap = document.getElementById('doc-kpis');

    const startW = last30.length ? Number(last30[0].weight) : null;
    const endW = last30.length ? Number(last30[last30.length - 1].weight) : null;
    const deltaW = startW !== null && endW !== null ? endW - startW : null;
    const avgSleep = avg(last30.map(c => Number(c.sleepHours)).filter(Number.isFinite));
    const avgEnergy = avg(last30.map(c => Number(c.energy)).filter(Number.isFinite));
    const avgPain = avg(last30.map(c => Number(c.pain)).filter(Number.isFinite));
    const avgMood = avg(last30.map(c => Number(c.mood)).filter(Number.isFinite));

    kpiWrap.innerHTML = `
      <div class="doc-kpi">
        <span>Weight (30d)</span>
        <strong>${endW !== null ? `${endW.toFixed(1)} lb` : '—'}</strong>
        <span>${deltaW !== null ? `${deltaW <= 0 ? '−' : '+'}${Math.abs(deltaW).toFixed(1)} lb (from ${startW.toFixed(1)})` : 'No entries'}</span>
      </div>
      <div class="doc-kpi">
        <span>Check-Ins / Streak</span>
        <strong>${last30.length} / ${computeStreak(state.checkins)}d</strong>
        <span>Logged in last 30d</span>
      </div>
      <div class="doc-kpi">
        <span>Avg Sleep</span>
        <strong>${avgSleep !== null ? `${avgSleep.toFixed(1)} hrs` : '—'}</strong>
        <span>Quality: ${last30.length ? `${avg(last30.map(c => Number(c.sleepQuality))).toFixed(1)}/10` : '—'}</span>
      </div>
      <div class="doc-kpi">
        <span>Avg Energy</span>
        <strong>${avgEnergy !== null ? `${avgEnergy.toFixed(1)} / 10` : '—'}</strong>
        <span>Mood: ${avgMood !== null ? `${avgMood.toFixed(1)}/10` : '—'}</span>
      </div>
      <div class="doc-kpi">
        <span>Avg Pain</span>
        <strong>${avgPain !== null ? `${avgPain.toFixed(1)} / 10` : '—'}</strong>
        <span>Self-rated 1–10</span>
      </div>
    `;

    window.N1Charts.renderWeightChart(document.getElementById('doc-weight-spark'), last30, true);

    const adh14 = getDailyAdherence(14);
    const avgAdh = adh14.length ? `${Math.round(avg(adh14.map(d => d.pct)))}%` : '—';
    document.getElementById('doc-adherence-pct').textContent = avgAdh;

    const routineEl = document.getElementById('doc-routine-summary');
    if (!state.routineItems.length) {
      routineEl.innerHTML = '<p>No personal routine items recorded.</p>';
    } else {
      routineEl.innerHTML = ['Morning', 'Afternoon', 'Night'].map(cl => {
        const items = state.routineItems.filter(i => i.cluster === cl);
        if (!items.length) return '';
        const text = items.map(i => `${esc(i.name)} (${esc(i.dose)}, ${esc(i.time)})`).join('; ');
        return `<div class="doc-routine-group"><strong>${cl}:</strong> ${text}</div>`;
      }).join('');
    }

    const labsBody = document.getElementById('doc-labs-body');
    const latestByMarker = new Map();
    state.labs
      .slice()
      .sort((a, b) => b.date.localeCompare(a.date))
      .forEach(l => {
        if (!latestByMarker.has(l.name)) latestByMarker.set(l.name, l);
      });
    const recentLabs = Array.from(latestByMarker.values()).slice(0, 6);
    labsBody.innerHTML = recentLabs.length
      ? recentLabs.map(l => `<tr><td>${esc(l.date)}</td><td>${esc(l.name)}</td><td><strong>${esc(l.value)} ${esc(l.unit)}</strong></td></tr>`).join('')
      : '<tr><td colspan="3">No lab results logged.</td></tr>';

    const symBody = document.getElementById('doc-symptoms-body');
    const recentSyms = state.symptoms
      .filter(s => s.start >= start30 || !s.end || s.end >= start30)
      .sort((a, b) => b.start.localeCompare(a.start))
      .slice(0, 6);
    symBody.innerHTML = recentSyms.length
      ? recentSyms.map(s => `
          <tr>
            <td>${esc(s.start)}</td>
            <td>${esc(s.end || 'Ongoing')}</td>
            <td>${esc(s.name)}</td>
            <td>${s.severity}/10</td>
            <td>${esc(s.notes || '—')}</td>
          </tr>
        `).join('')
      : '<tr><td colspan="5">No symptoms logged in the last 30 days.</td></tr>';

    const notesList = document.getElementById('doc-notes-list');
    const noted = last30
      .filter(c => c.notes && c.notes.trim())
      .slice(-5)
      .reverse();
    notesList.innerHTML = noted.length
      ? noted.map(c => `<li><strong>${esc(c.date)} (${Number(c.weight).toFixed(1)} lb):</strong> ${esc(c.notes)}</li>`).join('')
      : '<li>No check-in notes recorded in the last 30 days.</li>';
  }

  function renderAll() {
    renderModeChrome();
    renderLanding();
    renderCheckinView();
    renderRoutineView();
    renderSymptomsView();
    renderLabsView();
    renderChartsView();
    renderDoctorExport();
  }

  // --- Event Wiring ---
  function initDates() {
    const today = todayISO();
    ['ci-date', 'routine-date', 'sym-start', 'lab-date'].forEach(id => {
      const el = document.getElementById(id);
      if (el && !el.value) el.value = today;
    });
  }

  function bindSliders() {
    [
      ['ci-sleep-quality', 'ci-sleep-quality-val'],
      ['ci-energy', 'ci-energy-val'],
      ['ci-pain', 'ci-pain-val'],
      ['ci-mood', 'ci-mood-val'],
      ['sym-severity', 'sym-severity-val']
    ].forEach(([inputId, outId]) => {
      const inp = document.getElementById(inputId);
      const out = document.getElementById(outId);
      if (inp && out) {
        out.textContent = inp.value;
        inp.addEventListener('input', () => {
          out.textContent = inp.value;
        });
      }
    });
  }

  function bindEvents() {
    // Navigation buttons
    document.addEventListener('click', (e) => {
      const navBtn = e.target.closest('[data-nav]');
      if (navBtn) {
        navigateTo(navBtn.getAttribute('data-nav'));
        return;
      }

      const delCi = e.target.closest('[data-del-checkin]');
      if (delCi) {
        const id = delCi.getAttribute('data-del-checkin');
        state.checkins = state.checkins.filter(c => c.id !== id);
        saveState();
        renderAll();
        showToast('Check-in removed.');
        return;
      }

      const delRt = e.target.closest('[data-del-routine]');
      if (delRt) {
        const id = delRt.getAttribute('data-del-routine');
        state.routineItems = state.routineItems.filter(r => r.id !== id);
        Object.keys(state.routineChecks).forEach(d => {
          state.routineChecks[d] = (state.routineChecks[d] || []).filter(x => x !== id);
        });
        saveState();
        renderAll();
        showToast('Routine item removed.');
        return;
      }

      const delSym = e.target.closest('[data-del-symptom]');
      if (delSym) {
        const id = delSym.getAttribute('data-del-symptom');
        state.symptoms = state.symptoms.filter(s => s.id !== id);
        saveState();
        renderAll();
        showToast('Symptom entry removed.');
        return;
      }

      const delLab = e.target.closest('[data-del-lab]');
      if (delLab) {
        const id = delLab.getAttribute('data-del-lab');
        state.labs = state.labs.filter(l => l.id !== id);
        saveState();
        renderAll();
        showToast('Lab entry removed.');
        return;
      }

      const rangeBtn = e.target.closest('[data-range]');
      if (rangeBtn) {
        weightRange = rangeBtn.getAttribute('data-range');
        document.querySelectorAll('.range-btn').forEach(b => b.classList.toggle('active', b === rangeBtn));
        renderChartsView();
      }
    });

    // Routine checkbox toggle
    document.addEventListener('change', (e) => {
      if (e.target.matches('[data-toggle-routine]')) {
        const id = e.target.getAttribute('data-toggle-routine');
        const date = document.getElementById('routine-date').value || todayISO();
        const set = new Set(state.routineChecks[date] || []);
        if (e.target.checked) set.add(id);
        else set.delete(id);
        state.routineChecks[date] = Array.from(set);
        saveState();
        renderAll();
      }
    });

    // Mode toggle buttons
    const toggleMode = () => {
      const next = currentMode === 'demo' ? 'personal' : 'demo';
      setMode(next);
      showToast(next === 'demo' ? 'Switched to Demo Mode (362.3 → 283.2 lb).' : 'Switched to My Local Log.');
    };
    document.getElementById('mode-toggle-btn').addEventListener('click', toggleMode);
    document.getElementById('banner-switch-btn').addEventListener('click', toggleMode);

    document.getElementById('banner-reset-demo-btn').addEventListener('click', () => {
      state = window.N1Demo.buildDemoData();
      saveModeState('demo', state);
      renderAll();
      showToast('Demo journey reset to default.');
    });

    // Check-In submit (upserts by date so re-logging today cleanly updates)
    document.getElementById('checkin-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const date = document.getElementById('ci-date').value;
      const weight = parseFloat(document.getElementById('ci-weight').value);
      const sleepHours = parseFloat(document.getElementById('ci-sleep-hours').value);
      const sleepQuality = parseInt(document.getElementById('ci-sleep-quality').value, 10);
      const energy = parseInt(document.getElementById('ci-energy').value, 10);
      const pain = parseInt(document.getElementById('ci-pain').value, 10);
      const mood = parseInt(document.getElementById('ci-mood').value, 10);
      const notes = document.getElementById('ci-notes').value.trim();

      if (!date || !Number.isFinite(weight) || weight <= 0 || !Number.isFinite(sleepHours) || sleepHours < 0) {
        showToast('Please enter a valid date, weight, and sleep hours.');
        return;
      }

      const existingIdx = state.checkins.findIndex(c => c.date === date);
      const entry = {
        id: existingIdx >= 0 ? state.checkins[existingIdx].id : `ci-${Date.now()}`,
        date,
        weight: Math.round(weight * 10) / 10,
        sleepHours: Math.round(sleepHours * 100) / 100,
        sleepQuality,
        energy,
        pain,
        mood,
        notes
      };

      if (existingIdx >= 0) state.checkins[existingIdx] = entry;
      else state.checkins.push(entry);

      saveState();
      renderAll();
      document.getElementById('ci-notes').value = '';
      showToast(`Check-in saved locally for ${date}.`);
    });

    // Routine date change & add item
    document.getElementById('routine-date').addEventListener('change', renderRoutineView);
    document.getElementById('routine-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const cluster = document.getElementById('rt-cluster').value;
      const name = document.getElementById('rt-name').value.trim();
      const dose = document.getElementById('rt-dose').value.trim();
      const time = document.getElementById('rt-time').value;
      if (!name || !dose) {
        showToast('Please enter an item name and your dose/amount label.');
        return;
      }
      state.routineItems.push({
        id: `rt-${Date.now()}`,
        cluster,
        name,
        dose,
        time: time || '08:00'
      });
      saveState();
      renderAll();
      document.getElementById('rt-name').value = '';
      document.getElementById('rt-dose').value = '';
      showToast(`Added "${name}" to ${cluster}.`);
    });

    // Symptom submit
    document.getElementById('symptom-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const name = document.getElementById('sym-name').value.trim();
      const severity = parseInt(document.getElementById('sym-severity').value, 10);
      const start = document.getElementById('sym-start').value;
      const end = document.getElementById('sym-end').value;
      const notes = document.getElementById('sym-notes').value.trim();
      if (!name || !start) {
        showToast('Please enter a symptom name and start date.');
        return;
      }
      state.symptoms.push({
        id: `sym-${Date.now()}`,
        name,
        severity,
        start,
        end: end || '',
        notes
      });
      saveState();
      renderAll();
      document.getElementById('sym-name').value = '';
      document.getElementById('sym-end').value = '';
      document.getElementById('sym-notes').value = '';
      showToast('Symptom logged locally.');
    });

    // Lab submit & marker selector
    document.getElementById('lab-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const name = document.getElementById('lab-name').value.trim();
      const value = parseFloat(document.getElementById('lab-value').value);
      const unit = document.getElementById('lab-unit').value.trim();
      const date = document.getElementById('lab-date').value;
      if (!name || !Number.isFinite(value) || !unit || !date) {
        showToast('Please complete marker name, value, unit, and date.');
        return;
      }
      state.labs.push({
        id: `lab-${Date.now()}`,
        name,
        value,
        unit,
        date
      });
      selectedLabMarker = name;
      saveState();
      renderAll();
      document.getElementById('lab-value').value = '';
      showToast(`Saved ${name} (${value} ${unit}).`);
    });

    document.getElementById('lab-chart-select').addEventListener('change', (e) => {
      selectedLabMarker = e.target.value;
      window.N1Charts.renderLabTrendChart(
        document.getElementById('lab-trend-chart'),
        state.labs,
        selectedLabMarker
      );
    });

    // Doctor Export actions
    document.getElementById('print-pdf-btn').addEventListener('click', () => {
      renderDoctorExport();
      window.print();
    });

    document.getElementById('download-json-btn').addEventListener('click', () => {
      const payload = {
        app: 'N1 — Track your rebuild (I am Daniel / Aergia Studio)',
        mode: currentMode,
        exportedAt: new Date().toISOString(),
        disclaimer: 'Personal self-tracking export only. Not medical advice.',
        data: state
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `n1-backup-${todayISO()}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      showToast('Exported local JSON backup.');
    });

    document.getElementById('clear-local-btn').addEventListener('click', () => {
      if (currentMode === 'demo') {
        setMode('personal');
        showToast('Switched to your clean local log.');
        return;
      }
      state = window.N1Demo.buildEmptyData();
      saveState();
      renderAll();
      showToast('Personal local log cleared.');
    });
  }

  // --- Bootstrap ---
  document.addEventListener('DOMContentLoaded', () => {
    try {
      const savedMode = localStorage.getItem(KEY_MODE);
      if (savedMode === 'personal' || savedMode === 'demo') {
        currentMode = savedMode;
      }
    } catch (_) {}

    state = loadModeState(currentMode);
    initDates();
    bindSliders();
    bindEvents();
    renderAll();
  });
})();
