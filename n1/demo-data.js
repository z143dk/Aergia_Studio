/* N1 Demo Dataset — Sanitized 362.3 lb -> 283.2 lb Rebuild Journey at 54
 * Strictly educational/self-tracking lifestyle examples.
 * Zero medical advice, zero dosing recommendations, zero compound sales or sourcing.
 */

(function (global) {
  function isoDateOffset(daysAgo) {
    const d = new Date();
    d.setHours(12, 0, 0, 0);
    d.setDate(d.getDate() - daysAgo);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }

  function buildDemoData() {
    // Historical milestones spanning ~11 months from 362.3 lb down to 288.4 lb (31 days ago)
    const milestones = [
      { daysAgo: 330, weight: 362.3, sleepHours: 5.8, sleepQuality: 4, energy: 4, pain: 7, mood: 5, notes: 'Day 1 of rebuilding at 54. Committed to one honest log each morning and a 15-minute walk.' },
      { daysAgo: 300, weight: 354.6, sleepHours: 6.1, sleepQuality: 5, energy: 5, pain: 6, mood: 6, notes: 'Cut late-night snacks and started consistent morning hydration.' },
      { daysAgo: 270, weight: 345.9, sleepHours: 6.4, sleepQuality: 5, energy: 5, pain: 6, mood: 6, notes: 'Morning walks feel noticeably easier on the knees.' },
      { daysAgo: 240, weight: 337.2, sleepHours: 6.7, sleepQuality: 6, energy: 6, pain: 5, mood: 7, notes: 'Protein-first breakfast stabilizing afternoon energy.' },
      { daysAgo: 210, weight: 328.8, sleepHours: 6.9, sleepQuality: 6, energy: 6, pain: 5, mood: 7, notes: 'Reviewed 90-day self-tracking summary with primary care doctor.' },
      { daysAgo: 180, weight: 320.4, sleepHours: 7.1, sleepQuality: 7, energy: 7, pain: 4, mood: 7, notes: 'Six-month checkpoint: steadier sleep rhythm and less morning stiffness.' },
      { daysAgo: 150, weight: 312.5, sleepHours: 7.2, sleepQuality: 7, energy: 7, pain: 4, mood: 8, notes: 'Added 10-minute afternoon mobility work.' },
      { daysAgo: 120, weight: 304.8, sleepHours: 7.4, sleepQuality: 7, energy: 7, pain: 4, mood: 8, notes: 'Crossed 55+ lb down; energy staying steady into evening.' },
      { daysAgo: 90,  weight: 297.6, sleepHours: 7.5, sleepQuality: 8, energy: 8, pain: 3, mood: 8, notes: 'Broke below 300 lb. Sleep quality noticeably deeper with screens off by 9:30 PM.' },
      { daysAgo: 60,  weight: 292.1, sleepHours: 7.5, sleepQuality: 8, energy: 8, pain: 3, mood: 8, notes: 'Consistent daily routine even during travel week.' },
      { daysAgo: 35,  weight: 288.9, sleepHours: 7.4, sleepQuality: 7, energy: 8, pain: 3, mood: 8, notes: 'Prepared questions for upcoming annual checkup.' }
    ];

    // Last 30 days of daily check-ins (288.2 -> 283.2 lb) so charts, streak, and 30d doctor export are rich
    const dailyWeights = [
      288.2, 288.0, 287.9, 287.6, 287.8, 287.4, 287.1, 286.9, 287.0, 286.7,
      286.5, 286.3, 286.1, 286.2, 285.9, 285.7, 285.4, 285.5, 285.2, 285.0,
      284.8, 284.9, 284.6, 284.4, 284.2, 284.1, 283.9, 283.7, 283.5, 283.2
    ];
    const dailySleep = [
      7.0, 7.5, 6.5, 7.5, 7.25, 8.0, 7.5, 6.75, 7.25, 7.75,
      7.5, 7.0, 7.75, 7.5, 6.5, 7.5, 8.0, 7.25, 7.5, 7.75,
      7.5, 7.0, 7.5, 7.75, 8.0, 7.5, 7.25, 7.75, 7.5, 7.75
    ];
    const dailyQuality = [
      7, 8, 6, 8, 7, 8, 8, 6, 7, 8,
      8, 7, 8, 8, 6, 8, 9, 7, 8, 8,
      8, 7, 8, 8, 9, 8, 7, 8, 8, 8
    ];
    const dailyEnergy = [
      7, 8, 6, 8, 7, 8, 8, 6, 7, 8,
      8, 7, 8, 8, 6, 8, 9, 7, 8, 8,
      8, 7, 8, 8, 9, 8, 8, 8, 8, 9
    ];
    const dailyPain = [
      3, 3, 4, 3, 3, 2, 2, 3, 3, 2,
      2, 3, 2, 2, 3, 2, 2, 3, 2, 2,
      2, 3, 2, 2, 2, 2, 2, 2, 2, 2
    ];
    const dailyMood = [
      7, 8, 7, 8, 8, 8, 8, 7, 8, 8,
      8, 8, 9, 8, 7, 8, 9, 8, 8, 9,
      8, 8, 8, 9, 9, 8, 8, 9, 9, 9
    ];
    const dailyNotesMap = {
      0: '283.2 lb today — down 79.1 lb from 362.3 lb. Calm energy after 25-min morning walk.',
      2: 'Slept well; knee felt steady on uphill loop.',
      5: 'Solid 8 hours of sleep; best afternoon focus all week.',
      8: 'Light mobility session kept lower back loose.',
      15: 'Shorter sleep night (6.5 h) — noticed clear link to lower afternoon energy.',
      22: 'Consistent protein-first breakfast and evening screen cutoff.',
      29: 'Started final 30-day sprint before physician follow-up.'
    };

    const checkins = [];
    milestones.forEach((m, i) => {
      checkins.push({
        id: `demo-m-${i}`,
        date: isoDateOffset(m.daysAgo),
        weight: m.weight,
        sleepHours: m.sleepHours,
        sleepQuality: m.sleepQuality,
        energy: m.energy,
        pain: m.pain,
        mood: m.mood,
        notes: m.notes
      });
    });

    for (let idx = 0; idx < 30; idx++) {
      const daysAgo = 29 - idx;
      checkins.push({
        id: `demo-d-${daysAgo}`,
        date: isoDateOffset(daysAgo),
        weight: dailyWeights[idx],
        sleepHours: dailySleep[idx],
        sleepQuality: dailyQuality[idx],
        energy: dailyEnergy[idx],
        pain: dailyPain[idx],
        mood: dailyMood[idx],
        notes: dailyNotesMap[daysAgo] || ''
      });
    }

    // User-entered personal routine examples (purely lifestyle/tracking, zero dosing advice)
    const routineItems = [
      { id: 'rt-1', cluster: 'Morning', name: 'Morning Weigh-In & Check-In', dose: '1 entry', time: '06:45' },
      { id: 'rt-2', cluster: 'Morning', name: 'Hydration + Electrolytes', dose: '16 oz water', time: '07:00' },
      { id: 'rt-3', cluster: 'Morning', name: 'Outdoor Sunlight Walk', dose: '25 min', time: '07:15' },
      { id: 'rt-4', cluster: 'Afternoon', name: 'Protein-First Lunch', dose: '40 g target', time: '12:30' },
      { id: 'rt-5', cluster: 'Afternoon', name: 'Joint Mobility & Stretch', dose: '10 min', time: '15:30' },
      { id: 'rt-6', cluster: 'Night', name: 'Kitchen Closed Window', dose: '3 h pre-sleep', time: '19:30' },
      { id: 'rt-7', cluster: 'Night', name: 'Screens Off & Wind-Down', dose: '30 min', time: '21:30' }
    ];

    // Seed last 14 days of routine check-offs
    const routineChecks = {};
    const patterns = [
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'], // today: 100%
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-6'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-5', 'rt-6'],
      ['rt-1', 'rt-2', 'rt-3', 'rt-4', 'rt-5', 'rt-6', 'rt-7']
    ];
    patterns.forEach((ids, daysAgo) => {
      routineChecks[isoDateOffset(daysAgo)] = ids.slice();
    });

    const symptoms = [
      {
        id: 'sym-1',
        name: 'Mild right knee stiffness after steep walk',
        severity: 3,
        start: isoDateOffset(18),
        end: isoDateOffset(16),
        notes: 'Settled after two flatter walk days and extra gentle stretching.'
      },
      {
        id: 'sym-2',
        name: 'Afternoon energy dip',
        severity: 4,
        start: isoDateOffset(15),
        end: isoDateOffset(15),
        notes: 'Followed a 6.5-hour sleep night; improved next day after 7.5 hours.'
      },
      {
        id: 'sym-3',
        name: 'Upper-back tightness',
        severity: 2,
        start: isoDateOffset(6),
        end: isoDateOffset(5),
        notes: 'Long desk afternoon; afternoon mobility routine helped.'
      }
    ];

    const labs = [
      { id: 'lab-1',  name: 'HbA1c',              value: 7.4, unit: '%',     date: isoDateOffset(320) },
      { id: 'lab-2',  name: 'HbA1c',              value: 6.5, unit: '%',     date: isoDateOffset(210) },
      { id: 'lab-3',  name: 'HbA1c',              value: 5.9, unit: '%',     date: isoDateOffset(105) },
      { id: 'lab-4',  name: 'HbA1c',              value: 5.5, unit: '%',     date: isoDateOffset(14)  },
      { id: 'lab-5',  name: 'Fasting Glucose',    value: 142, unit: 'mg/dL', date: isoDateOffset(320) },
      { id: 'lab-6',  name: 'Fasting Glucose',    value: 118, unit: 'mg/dL', date: isoDateOffset(210) },
      { id: 'lab-7',  name: 'Fasting Glucose',    value: 102, unit: 'mg/dL', date: isoDateOffset(105) },
      { id: 'lab-8',  name: 'Fasting Glucose',    value: 93,  unit: 'mg/dL', date: isoDateOffset(14)  },
      { id: 'lab-9',  name: 'Triglycerides',      value: 248, unit: 'mg/dL', date: isoDateOffset(320) },
      { id: 'lab-10', name: 'Triglycerides',      value: 184, unit: 'mg/dL', date: isoDateOffset(210) },
      { id: 'lab-11', name: 'Triglycerides',      value: 141, unit: 'mg/dL', date: isoDateOffset(105) },
      { id: 'lab-12', name: 'Triglycerides',      value: 116, unit: 'mg/dL', date: isoDateOffset(14)  },
      { id: 'lab-13', name: 'Resting Heart Rate', value: 84,  unit: 'bpm',   date: isoDateOffset(320) },
      { id: 'lab-14', name: 'Resting Heart Rate', value: 74,  unit: 'bpm',   date: isoDateOffset(210) },
      { id: 'lab-15', name: 'Resting Heart Rate', value: 68,  unit: 'bpm',   date: isoDateOffset(105) },
      { id: 'lab-16', name: 'Resting Heart Rate', value: 63,  unit: 'bpm',   date: isoDateOffset(14)  }
    ];

    return {
      checkins,
      routineItems,
      routineChecks,
      symptoms,
      labs
    };
  }

  function buildEmptyData() {
    return {
      checkins: [],
      routineItems: [],
      routineChecks: {},
      symptoms: [],
      labs: []
    };
  }

  global.N1Demo = {
    isoDateOffset,
    buildDemoData,
    buildEmptyData
  };
})(window);
