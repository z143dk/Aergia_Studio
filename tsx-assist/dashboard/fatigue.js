/* TSX Assist — N1-Pattern Local-First Pre-Drive Fatigue Check-In
   Strictly personal self-reflection. Zero medical advice, zero diagnoses,
   zero dosing/medication guidance, zero cloud sync (browser localStorage only). */

window.TSXFatigue = (function () {
  "use strict";

  const STORAGE_KEY = "tsx_assist_fatigue_entries_v1";
  const HABITS_KEY = "tsx_assist_fatigue_habits_v1";

  const DEFAULT_HABITS = [
    { id: "h_mount", label: "Phone mounted securely before putting car in Drive", done: true },
    { id: "h_mirrors", label: "Mirrors, seat posture, and windshield clarity checked", done: true },
    { id: "h_water", label: "Water packed for the commute", done: false },
  ];

  const SAMPLE_ENTRIES = [
    {
      id: "demo_5",
      date: "2026-12-20",
      time: "07:15",
      sleepHours: 7.5,
      sleepQuality: 8,
      alertness: 8,
      eyeFatigue: 2,
      driveMins: 35,
      habitsDone: 3,
      habitsTotal: 3,
      level: "ready",
      label: "Rested Self-Check",
      note: "Clear morning, Coleman Bridge commute",
    },
    {
      id: "demo_4",
      date: "2026-12-19",
      time: "07:20",
      sleepHours: 6.5,
      sleepQuality: 7,
      alertness: 7,
      eyeFatigue: 4,
      driveMins: 35,
      habitsDone: 2,
      habitsTotal: 3,
      level: "ready",
      label: "Rested Self-Check",
      note: "Normal pace, overcast sky",
    },
    {
      id: "demo_3",
      date: "2026-12-18",
      time: "17:40",
      sleepHours: 5.5,
      sleepQuality: 5,
      alertness: 5,
      eyeFatigue: 6,
      driveMins: 40,
      habitsDone: 2,
      habitsTotal: 3,
      level: "care",
      label: "Take Extra Care",
      note: "Long day — paused 10 min before driving home",
    },
    {
      id: "demo_2",
      date: "2026-12-17",
      time: "07:10",
      sleepHours: 7.0,
      sleepQuality: 7,
      alertness: 8,
      eyeFatigue: 3,
      driveMins: 35,
      habitsDone: 3,
      habitsTotal: 3,
      level: "ready",
      label: "Rested Self-Check",
      note: "Steady morning drive",
    },
    {
      id: "demo_1",
      date: "2026-12-16",
      time: "06:55",
      sleepHours: 8.0,
      sleepQuality: 8,
      alertness: 9,
      eyeFatigue: 2,
      driveMins: 35,
      habitsDone: 3,
      habitsTotal: 3,
      level: "ready",
      label: "Rested Self-Check",
      note: "Well rested",
    },
  ];

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function loadEntries() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch (_e) {
      return [];
    }
  }

  function saveEntries(entries) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries));
  }

  function loadHabits() {
    try {
      const raw = localStorage.getItem(HABITS_KEY);
      if (!raw) return DEFAULT_HABITS.map((h) => ({ ...h }));
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) && parsed.length ? parsed : DEFAULT_HABITS.map((h) => ({ ...h }));
    } catch (_e) {
      return DEFAULT_HABITS.map((h) => ({ ...h }));
    }
  }

  function saveHabits(habits) {
    localStorage.setItem(HABITS_KEY, JSON.stringify(habits));
  }

  /* Purely transparent, non-medical reflection summary based only on user inputs */
  function evaluateSelfCheck(sleepHours, sleepQuality, alertness, eyeFatigue, driveMins) {
    const flags = [];
    if (sleepHours < 5.5) flags.push(`short sleep (${sleepHours}h)`);
    else if (sleepHours < 6.5) flags.push(`under 6.5h sleep (${sleepHours}h)`);
    if (alertness <= 4) flags.push(`low self-rated alertness (${alertness}/10)`);
    else if (alertness <= 6) flags.push(`moderate alertness (${alertness}/10)`);
    if (eyeFatigue >= 7) flags.push(`high eye/neck fatigue (${eyeFatigue}/10)`);
    if (sleepQuality <= 4) flags.push(`rough sleep quality (${sleepQuality}/10)`);
    if (driveMins >= 90 && (sleepHours < 6.5 || alertness <= 6)) {
      flags.push(`longer planned trip (${driveMins} min)`);
    }

    if (sleepHours < 5.0 || alertness <= 4 || eyeFatigue >= 8) {
      return {
        level: "rest",
        label: "Consider Resting First",
        detail:
          `You logged ${flags.join(", ")}. Consider pausing for a rest break, sharing the drive, or delaying departure. ` +
          "(Personal self-check only — not medical advice.)",
      };
    }

    if (flags.length > 0) {
      return {
        level: "care",
        label: "Take Extra Care",
        detail:
          `You logged ${flags.join(", ")}. Plan extra following space, stay mindful of lane drift, and take a break if drowsy. ` +
          "(Personal self-check only — not medical advice.)",
      };
    }

    return {
      level: "ready",
      label: "Rested Self-Check",
      detail:
        `You logged ${sleepHours}h sleep, ${alertness}/10 alertness, and ${eyeFatigue}/10 eye fatigue for a ${driveMins}-minute drive. ` +
        "Keep both hands on the wheel and eyes on the road. (Personal self-check only — not medical advice.)",
    };
  }

  function computeStreak(entries) {
    if (!entries.length) return 0;
    const uniqueDates = Array.from(new Set(entries.map((e) => e.date))).sort().reverse();
    let streak = 1;
    for (let i = 1; i < uniqueDates.length; i++) {
      const prev = new Date(uniqueDates[i - 1] + "T12:00:00");
      const curr = new Date(uniqueDates[i] + "T12:00:00");
      const diffDays = Math.round((prev - curr) / 86400000);
      if (diffDays === 1) streak += 1;
      else break;
    }
    return streak;
  }

  function init() {
    const form = document.getElementById("fatigue-form");
    if (!form) return;

    const sleepH = document.getElementById("f-sleep-hours");
    const sleepQ = document.getElementById("f-sleep-quality");
    const alertEl = document.getElementById("f-alertness");
    const eyeEl = document.getElementById("f-eye-fatigue");
    const minsEl = document.getElementById("f-drive-mins");
    const noteEl = document.getElementById("f-note");
    const routineList = document.getElementById("fatigue-routine-list");
    const newHabitEl = document.getElementById("f-new-habit");
    const addHabitBtn = document.getElementById("btn-add-habit");
    const exportBtn = document.getElementById("btn-export-fatigue");
    const seedBtn = document.getElementById("btn-seed-fatigue");
    const clearBtn = document.getElementById("btn-clear-fatigue");
    const toast = document.getElementById("fatigue-toast");
    const readinessBox = document.getElementById("fatigue-readiness-box");
    const readinessTitle = document.getElementById("fatigue-readiness-title");
    const readinessDetail = document.getElementById("fatigue-readiness-detail");
    const historyBody = document.getElementById("fatigue-history-tbody");
    const streakBadge = document.getElementById("fatigue-streak-badge");
    const chartWrap = document.getElementById("fatigue-chart-wrap");

    let habits = loadHabits();
    let entries = loadEntries();

    function setToast(msg) {
      if (toast) toast.textContent = msg;
    }

    function updatePreview() {
      const res = evaluateSelfCheck(
        parseFloat(sleepH.value) || 0,
        parseInt(sleepQ.value, 10) || 1,
        parseInt(alertEl.value, 10) || 1,
        parseInt(eyeEl.value, 10) || 1,
        parseInt(minsEl.value, 10) || 15
      );
      readinessBox.className = "readiness-box level-" + res.level;
      readinessTitle.textContent = res.label;
      readinessDetail.textContent = res.detail;
    }

    function renderHabits() {
      routineList.innerHTML = habits
        .map(
          (h, idx) => `
          <div class="routine-item">
            <label>
              <input type="checkbox" data-habit-idx="${idx}" ${h.done ? "checked" : ""} />
              <span>${esc(h.label)}</span>
            </label>
            <button type="button" class="btn btn-sm" data-remove-habit="${idx}" aria-label="Remove habit">Remove</button>
          </div>
        `
        )
        .join("");

      routineList.querySelectorAll("input[data-habit-idx]").forEach((cb) => {
        cb.addEventListener("change", () => {
          const i = parseInt(cb.getAttribute("data-habit-idx"), 10);
          habits[i].done = cb.checked;
          saveHabits(habits);
        });
      });

      routineList.querySelectorAll("button[data-remove-habit]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const i = parseInt(btn.getAttribute("data-remove-habit"), 10);
          habits.splice(i, 1);
          saveHabits(habits);
          renderHabits();
        });
      });
    }

    function renderHistory() {
      const streak = computeStreak(entries);
      streakBadge.textContent = `${streak}-day streak`;

      if (!entries.length) {
        historyBody.innerHTML = '<tr><td colspan="4">No local check-ins saved yet.</td></tr>';
      } else {
        historyBody.innerHTML = entries
          .slice(0, 14)
          .map((e) => {
            const badgeCls =
              e.level === "rest" ? "badge-warning" : e.level === "care" ? "badge-caution" : "badge-ok";
            return `
              <tr>
                <td><strong>${esc(e.date)}</strong><br/><span style="color:#64748b;font-size:0.82rem;">${esc(e.time || "")}</span></td>
                <td>${esc(e.sleepHours)}h <span style="color:#64748b;">(Q${esc(e.sleepQuality)}/10)</span></td>
                <td>${esc(e.alertness)}/10 <span style="color:#64748b;">(Eye ${esc(e.eyeFatigue)}/10)</span></td>
                <td>
                  <span class="badge ${badgeCls}">${esc(e.label)}</span>
                  ${e.note ? `<div style="margin-top:4px;font-size:0.84rem;color:#475569;">${esc(e.note)}</div>` : ""}
                </td>
              </tr>
            `;
          })
          .join("");
      }

      if (window.TSXCharts) {
        window.TSXCharts.renderFatigueChart(chartWrap, entries);
      }
    }

    [sleepH, sleepQ, alertEl, eyeEl, minsEl].forEach((el) => {
      el.addEventListener("input", updatePreview);
    });

    addHabitBtn.addEventListener("click", () => {
      const label = (newHabitEl.value || "").trim();
      if (!label) return;
      habits.push({ id: "h_" + Date.now(), label, done: false });
      saveHabits(habits);
      newHabitEl.value = "";
      renderHabits();
    });

    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const sH = parseFloat(sleepH.value) || 0;
      const sQ = parseInt(sleepQ.value, 10) || 1;
      const al = parseInt(alertEl.value, 10) || 1;
      const ef = parseInt(eyeEl.value, 10) || 1;
      const dm = parseInt(minsEl.value, 10) || 15;
      const res = evaluateSelfCheck(sH, sQ, al, ef, dm);
      const now = new Date();
      const dateStr = now.toISOString().slice(0, 10);
      const timeStr = now.toTimeString().slice(0, 5);
      const doneCnt = habits.filter((h) => h.done).length;

      entries.unshift({
        id: "chk_" + Date.now(),
        date: dateStr,
        time: timeStr,
        sleepHours: sH,
        sleepQuality: sQ,
        alertness: al,
        eyeFatigue: ef,
        driveMins: dm,
        habitsDone: doneCnt,
        habitsTotal: habits.length,
        level: res.level,
        label: res.label,
        note: (noteEl.value || "").trim(),
      });

      saveEntries(entries);
      noteEl.value = "";
      updatePreview();
      renderHistory();
      setToast(`Saved locally (${dateStr} ${timeStr}) — ${res.label}.`);
    });

    seedBtn.addEventListener("click", () => {
      entries = SAMPLE_ENTRIES.map((e) => ({ ...e }));
      saveEntries(entries);
      renderHistory();
      setToast("Loaded 5-day sample pre-drive check-in history locally.");
    });

    clearBtn.addEventListener("click", () => {
      entries = [];
      saveEntries(entries);
      renderHistory();
      setToast("Cleared local fatigue check-in log.");
    });

    exportBtn.addEventListener("click", () => {
      const payload = {
        exported_from: "TSX Assist Pre-Drive Fatigue Check-In (N1 Pattern)",
        disclaimer:
          "Personal self-reflection log only. Not medical advice or a fitness-to-drive determination.",
        exported_at_utc: new Date().toISOString(),
        habits,
        entries,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "tsx_assist_fatigue_checkins.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setToast("Exported local fatigue check-ins as JSON.");
    });

    renderHabits();
    updatePreview();
    renderHistory();
  }

  return { init };
})();
