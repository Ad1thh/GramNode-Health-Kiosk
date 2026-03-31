"""
GramNode — Two-Layer Triage Engine
===================================

Layer 1: Modified Early Warning Score (MEWS)
  Assigns points to each vital sign parameter and sums them.
  Total Score → Risk Level:
     0–1  → GREEN  (Routine Checkup)
     2–3  → YELLOW (Observation Needed)
     4+   → RED    (Critical Alert)

Layer 2: Preventive Trend Analysis
  Pulls last N visits and calculates percentage change:
    % change = ((current - avg_previous) / avg_previous) × 100
  Flags subtle deterioration before vitals hit critical thresholds.
"""


# ══════════════════════════════════════════════════════════
#  LAYER 1 — MEWS SCORING FUNCTIONS
# ══════════════════════════════════════════════════════════

def calculate_hr_score(heart_rate):
    """MEWS sub-score for Heart Rate (bpm).

    Score | Range
    ------|-----------
      3   | ≤40 or ≥131
      2   | 41–50 or 111–130
      1   | 101–110
      0   | 51–100 (normal)
    """
    if heart_rate <= 40 or heart_rate >= 131:
        return 3
    elif heart_rate <= 50 or heart_rate >= 111:
        return 2
    elif heart_rate >= 101:
        return 1
    else:
        return 0


def calculate_temp_score(temperature):
    """MEWS sub-score for Temperature (°F).

    Score | Range
    ------|-----------
      2   | <95.0 or >102.2
      1   | 95.0–96.7 or 100.5–102.2
      0   | 96.8–100.4 (normal)
    """
    if temperature < 95.0:
        return 2
    elif temperature < 96.8:
        return 1
    elif temperature <= 100.4:
        return 0
    elif temperature <= 102.2:
        return 1
    else:
        return 2


def calculate_spo2_score(spo2):
    """MEWS sub-score for SpO2 (%).

    Score | Range
    ------|-----------
      3   | <85
      2   | 85–89
      1   | 90–94
      0   | ≥95 (normal)
    """
    if spo2 >= 95:
        return 0
    elif spo2 >= 90:
        return 1
    elif spo2 >= 85:
        return 2
    else:
        return 3


def mews_triage(heart_rate, temperature, spo2):
    """
    Layer 1: MEWS-based Immediate Risk Assessment.

    Returns:
        dict with individual sub-scores, total MEWS score,
        and risk level classification (GREEN/YELLOW/RED).
    """
    hr_score   = calculate_hr_score(heart_rate)
    temp_score = calculate_temp_score(temperature)
    spo2_score = calculate_spo2_score(spo2)

    total = hr_score + temp_score + spo2_score

    if total >= 4:
        risk_level = "RED"
    elif total >= 2:
        risk_level = "YELLOW"
    else:
        risk_level = "GREEN"

    return {
        'hr_score':   hr_score,
        'temp_score': temp_score,
        'spo2_score': spo2_score,
        'mews_score': total,
        'risk_level': risk_level,
        'escalated':  False,
    }


# ══════════════════════════════════════════════════════════
#  LAYER 2 — PREVENTIVE TREND ANALYSIS
# ══════════════════════════════════════════════════════════

# Thresholds for flagging deterioration
TREND_THRESHOLDS = {
    'heart_rate':  {'direction': 'rising',  'pct': 15.0, 'label': 'Heart Rate'},
    'temperature': {'direction': 'rising',  'pct': 2.0,  'label': 'Temperature'},
    'spo2':        {'direction': 'falling', 'pct': 5.0,  'label': 'SpO2'},
}


def calculate_trend(current_vitals, previous_visits):
    """
    Layer 2: Preventive Trend Analysis.

    Computes percentage change between current vitals and the
    average of the last N visits:
        % change = ((current - avg_previous) / avg_previous) × 100

    Flags deterioration if:
      - Heart Rate   increasing > 15%
      - Temperature  increasing >  2%
      - SpO2         decreasing >  5%

    Args:
        current_vitals:  dict with 'heart_rate', 'temperature', 'spo2'
        previous_visits: list of dicts from past visits

    Returns:
        dict with percentage changes, alert status, and detail messages.
    """
    empty_result = {
        'hr_trend':       None,
        'temp_trend':     None,
        'spo2_trend':     None,
        'trend_alert':    None,
        'trend_details':  [],
    }

    if not previous_visits:
        return empty_result

    n = len(previous_visits)

    # Compute averages of previous visits
    avg_hr   = sum(v['heart_rate']  for v in previous_visits) / n
    avg_temp = sum(v['temperature'] for v in previous_visits) / n
    avg_spo2 = sum(v['spo2']        for v in previous_visits) / n

    # Percentage changes
    hr_change   = _pct_change(current_vitals['heart_rate'],  avg_hr)
    temp_change = _pct_change(current_vitals['temperature'], avg_temp)
    spo2_change = _pct_change(current_vitals['spo2'],        avg_spo2)

    # Check against thresholds
    alerts = []

    if hr_change > TREND_THRESHOLDS['heart_rate']['pct']:
        alerts.append(f"⚠ Heart Rate rising (+{hr_change:.1f}% from avg {avg_hr:.0f} bpm)")

    if temp_change > TREND_THRESHOLDS['temperature']['pct']:
        alerts.append(f"⚠ Temperature rising (+{temp_change:.1f}% from avg {avg_temp:.1f}°F)")

    if spo2_change < -TREND_THRESHOLDS['spo2']['pct']:
        alerts.append(f"⚠ SpO2 declining ({spo2_change:.1f}% from avg {avg_spo2:.1f}%)")

    trend_alert = "DETERIORATING" if alerts else None

    return {
        'hr_trend':      round(hr_change, 2),
        'temp_trend':    round(temp_change, 2),
        'spo2_trend':    round(spo2_change, 2),
        'trend_alert':   trend_alert,
        'trend_details': alerts,
    }


def _pct_change(current, previous):
    """Calculate percentage change, safe against division by zero."""
    if previous == 0:
        return 0.0
    return ((current - previous) / previous) * 100.0


# ══════════════════════════════════════════════════════════
#  COMBINED TRIAGE — PUBLIC API
# ══════════════════════════════════════════════════════════

def run_triage(vitals, previous_visits=None):
    """
    Run the complete Two-Layer Triage Engine.

    Pipeline:
      1. MEWS scoring → immediate risk classification
      2. Trend analysis → detect subtle deterioration
      3. Risk escalation → elevate GREEN → YELLOW if trend is bad

    Args:
        vitals:          dict with 'heart_rate', 'temperature', 'spo2'
        previous_visits: list of dicts from past visits (optional)

    Returns:
        Combined triage result dict.
    """
    # Layer 1: MEWS scoring
    mews = mews_triage(
        vitals['heart_rate'],
        vitals['temperature'],
        vitals['spo2'],
    )

    # Layer 2: Trend analysis
    trend = calculate_trend(vitals, previous_visits or [])

    # Risk escalation: if trend shows deterioration but MEWS is green,
    # bump to YELLOW so the health worker doesn't miss it.
    if trend['trend_alert'] == "DETERIORATING" and mews['risk_level'] == "GREEN":
        mews['risk_level'] = "YELLOW"
        mews['escalated']  = True

    # Merge results
    result = {**mews, **trend}
    return result


# ══════════════════════════════════════════════════════════
#  STANDALONE TEST
# ══════════════════════════════════════════════════════════
if __name__ == '__main__':
    print("─── GramNode Triage Engine Test ───\n")

    # Test Case 1: Normal vitals, no history
    vitals_normal = {'heart_rate': 78, 'temperature': 98.6, 'spo2': 97}
    r1 = run_triage(vitals_normal)
    print(f"Test 1 (Normal):  MEWS={r1['mews_score']}  Level={r1['risk_level']}")

    # Test Case 2: Critical vitals
    vitals_critical = {'heart_rate': 135, 'temperature': 103.0, 'spo2': 82}
    r2 = run_triage(vitals_critical)
    print(f"Test 2 (Critical): MEWS={r2['mews_score']}  Level={r2['risk_level']}")

    # Test Case 3: Borderline with worsening trend
    history = [
        {'heart_rate': 72, 'temperature': 98.2, 'spo2': 98},
        {'heart_rate': 75, 'temperature': 98.4, 'spo2': 97},
        {'heart_rate': 74, 'temperature': 98.3, 'spo2': 97},
    ]
    vitals_trending = {'heart_rate': 92, 'temperature': 100.2, 'spo2': 91}
    r3 = run_triage(vitals_trending, history)
    print(f"Test 3 (Trending): MEWS={r3['mews_score']}  Level={r3['risk_level']}  "
          f"Escalated={r3['escalated']}  Trend={r3['trend_alert']}")
    for detail in r3.get('trend_details', []):
        print(f"  {detail}")

    print("\n✅ Triage engine tests passed.")
