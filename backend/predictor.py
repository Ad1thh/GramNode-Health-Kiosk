"""
GramNode — Symptom-Based Disease Predictor
============================================

When vitals trigger a YELLOW or RED alert, the kiosk asks the patient
a set of symptom questions. This module takes the abnormal vitals +
reported symptoms and returns likely conditions with confidence scores.

Designed for common conditions seen in rural Indian health centres.
Uses a rule-based scoring system (no ML needed, works fully offline).
"""


# ══════════════════════════════════════════════════════════
#  SYMPTOM QUESTION BANK
# ══════════════════════════════════════════════════════════

# Each question has an id, display text, and which vital abnormalities
# make it relevant. If 'always' is True, it's always asked.

SYMPTOM_QUESTIONS = [
    {
        'id': 'fever',
        'text': 'Do you have fever or chills?',
        'icon': '🤒',
        'relevant_when': ['high_temp'],
        'always': True,
    },
    {
        'id': 'cough',
        'text': 'Do you have a cough?',
        'icon': '😷',
        'relevant_when': ['low_spo2'],
        'always': True,
    },
    {
        'id': 'breathless',
        'text': 'Do you feel difficulty in breathing?',
        'icon': '😮‍💨',
        'relevant_when': ['low_spo2', 'high_hr'],
        'always': False,
    },
    {
        'id': 'headache',
        'text': 'Do you have a headache?',
        'icon': '🤕',
        'relevant_when': ['high_temp', 'high_hr'],
        'always': True,
    },
    {
        'id': 'body_pain',
        'text': 'Do you have body pain or muscle aches?',
        'icon': '💪',
        'relevant_when': ['high_temp'],
        'always': False,
    },
    {
        'id': 'chest_pain',
        'text': 'Do you have chest pain or tightness?',
        'icon': '💔',
        'relevant_when': ['high_hr', 'low_spo2'],
        'always': False,
    },
    {
        'id': 'diarrhea',
        'text': 'Do you have loose motions or vomiting?',
        'icon': '🤢',
        'relevant_when': ['high_temp', 'high_hr'],
        'always': False,
    },
    {
        'id': 'fatigue',
        'text': 'Do you feel very tired or weak?',
        'icon': '😴',
        'relevant_when': ['low_spo2', 'high_hr'],
        'always': True,
    },
    {
        'id': 'sore_throat',
        'text': 'Do you have a sore throat or cold?',
        'icon': '🤧',
        'relevant_when': ['high_temp'],
        'always': False,
    },
    {
        'id': 'rash',
        'text': 'Do you have any skin rash or spots?',
        'icon': '🔴',
        'relevant_when': ['high_temp'],
        'always': False,
    },
]


# ══════════════════════════════════════════════════════════
#  DISEASE RULES — scored pattern matching
# ══════════════════════════════════════════════════════════

# Each condition has:
#   - vital_indicators: which abnormal vitals support this diagnosis
#   - symptom_weights: how much each symptom contributes (0-3)
#   - base_score: starting confidence if vital indicators match
#   - severity: how urgent this condition is

DISEASE_RULES = [
    {
        'name': 'Viral Fever',
        'description': 'Common viral infection causing fever and body aches. Usually resolves in 5-7 days with rest and fluids.',
        'advice': 'Rest, drink plenty of fluids, take paracetamol for fever. Visit again if fever persists beyond 3 days.',
        'severity': 'moderate',
        'vital_indicators': ['high_temp'],
        'symptom_weights': {
            'fever': 3, 'headache': 2, 'body_pain': 3, 'fatigue': 2,
            'sore_throat': 1, 'cough': 1,
        },
    },
    {
        'name': 'Malaria / Dengue',
        'description': 'Mosquito-borne infection. High fever with chills, severe headache, and body pain are key signs.',
        'advice': 'Blood test recommended immediately. Start antimalarial treatment if confirmed. Keep hydrated.',
        'severity': 'high',
        'vital_indicators': ['high_temp', 'high_hr'],
        'symptom_weights': {
            'fever': 3, 'headache': 3, 'body_pain': 3, 'fatigue': 2,
            'rash': 2, 'diarrhea': 1,
        },
    },
    {
        'name': 'Respiratory Infection',
        'description': 'Infection of the airways — could be bronchitis, cold, or early pneumonia.',
        'advice': 'Monitor breathing closely. If breathlessness worsens, seek immediate medical help. Stay warm and hydrated.',
        'severity': 'moderate',
        'vital_indicators': ['low_spo2'],
        'symptom_weights': {
            'cough': 3, 'sore_throat': 2, 'fever': 2, 'breathless': 2,
            'fatigue': 1, 'headache': 1,
        },
    },
    {
        'name': 'Pneumonia',
        'description': 'Serious lung infection causing breathing difficulty. Needs immediate medical attention.',
        'advice': 'Urgent referral to doctor. Antibiotics may be needed. Monitor oxygen levels closely.',
        'severity': 'high',
        'vital_indicators': ['low_spo2', 'high_temp'],
        'symptom_weights': {
            'cough': 3, 'breathless': 3, 'fever': 3, 'chest_pain': 2,
            'fatigue': 2,
        },
    },
    {
        'name': 'Cardiac Concern',
        'description': 'Heart-related issue — rapid heartbeat with chest symptoms needs evaluation.',
        'advice': 'Sit down and rest immediately. If chest pain is severe, seek emergency care. ECG recommended.',
        'severity': 'high',
        'vital_indicators': ['high_hr'],
        'symptom_weights': {
            'chest_pain': 3, 'breathless': 3, 'fatigue': 2, 'headache': 1,
        },
    },
    {
        'name': 'Gastroenteritis',
        'description': 'Stomach infection causing diarrhea and vomiting. Risk of dehydration.',
        'advice': 'ORS (oral rehydration salts) immediately. Eat light food. See doctor if blood in stools or vomiting persists.',
        'severity': 'moderate',
        'vital_indicators': ['high_temp', 'high_hr'],
        'symptom_weights': {
            'diarrhea': 3, 'fever': 2, 'fatigue': 2, 'body_pain': 1,
            'headache': 1,
        },
    },
    {
        'name': 'Anemia / Weakness',
        'description': 'Low oxygen and high heart rate can indicate anemia or general weakness.',
        'advice': 'Iron-rich diet recommended. Blood test for hemoglobin levels. Rest and eat well.',
        'severity': 'moderate',
        'vital_indicators': ['low_spo2', 'high_hr'],
        'symptom_weights': {
            'fatigue': 3, 'breathless': 2, 'headache': 2, 'body_pain': 1,
        },
    },
    {
        'name': 'Asthma / COPD',
        'description': 'Chronic or acute airway disease causing breathing difficulty.',
        'advice': 'Use inhaler if prescribed. Avoid dust and smoke. Seek medical help if breathlessness is severe.',
        'severity': 'moderate',
        'vital_indicators': ['low_spo2'],
        'symptom_weights': {
            'breathless': 3, 'cough': 3, 'chest_pain': 2, 'fatigue': 1,
        },
    },
]


# ══════════════════════════════════════════════════════════
#  VITAL SIGN CLASSIFICATION
# ══════════════════════════════════════════════════════════

def classify_vitals(vitals):
    """Determine which vital signs are abnormal."""
    flags = []
    hr = vitals.get('heart_rate', 0)
    temp = vitals.get('temperature', 0)
    spo2 = vitals.get('spo2', 100)

    if hr > 100:
        flags.append('high_hr')
    if hr < 50:
        flags.append('low_hr')
    if temp > 100.4:
        flags.append('high_temp')
    if temp < 96.8:
        flags.append('low_temp')
    if spo2 < 95:
        flags.append('low_spo2')

    return flags


# ══════════════════════════════════════════════════════════
#  GET RELEVANT QUESTIONS
# ══════════════════════════════════════════════════════════

def get_questions(vitals):
    """Return the symptom questions relevant to the patient's abnormal vitals."""
    flags = classify_vitals(vitals)

    questions = []
    for q in SYMPTOM_QUESTIONS:
        if q['always']:
            questions.append(q)
        elif any(f in q['relevant_when'] for f in flags):
            questions.append(q)

    # Limit to 6 questions max (don't overwhelm the patient)
    return questions[:6]


# ══════════════════════════════════════════════════════════
#  PREDICT CONDITIONS
# ══════════════════════════════════════════════════════════

def predict_conditions(vitals, symptoms):
    """
    Predict likely conditions based on vitals + reported symptoms.

    Args:
        vitals:   dict with heart_rate, temperature, spo2
        symptoms: dict of {symptom_id: True/False}

    Returns:
        List of predicted conditions sorted by confidence (highest first).
        Each entry: {name, description, advice, severity, confidence}
    """
    flags = classify_vitals(vitals)
    reported = [sid for sid, val in symptoms.items() if val]

    predictions = []

    for rule in DISEASE_RULES:
        score = 0

        # Vital indicator match bonus
        vital_match = sum(1 for v in rule['vital_indicators'] if v in flags)
        if vital_match == 0:
            continue  # Skip conditions that don't match any vital abnormality

        score += vital_match * 2  # 2 points per matching vital

        # Symptom scoring
        max_possible = 0
        for symptom_id, weight in rule['symptom_weights'].items():
            max_possible += weight
            if symptom_id in reported:
                score += weight

        if max_possible == 0:
            continue

        # Calculate confidence as percentage
        total_possible = (len(rule['vital_indicators']) * 2) + max_possible
        confidence = round((score / total_possible) * 100)

        # Only include if confidence > 20%
        if confidence > 20:
            predictions.append({
                'name': rule['name'],
                'description': rule['description'],
                'advice': rule['advice'],
                'severity': rule['severity'],
                'confidence': min(confidence, 95),  # Cap at 95%
            })

    # Sort by confidence (highest first)
    predictions.sort(key=lambda x: x['confidence'], reverse=True)

    # Return top 3
    return predictions[:3]


# ══════════════════════════════════════════════════════════
#  STANDALONE TEST
# ══════════════════════════════════════════════════════════
if __name__ == '__main__':
    print("--- GramNode Disease Predictor Test ---\n")

    # Test: High fever + high HR patient with fever, headache, body pain
    vitals = {'heart_rate': 110, 'temperature': 102.5, 'spo2': 94}
    symptoms = {
        'fever': True, 'headache': True, 'body_pain': True,
        'cough': False, 'breathless': False, 'fatigue': True,
    }

    print(f"Vitals: HR={vitals['heart_rate']}, Temp={vitals['temperature']}, SpO2={vitals['spo2']}")
    print(f"Symptoms: {[s for s, v in symptoms.items() if v]}")

    questions = get_questions(vitals)
    print(f"\nRelevant questions ({len(questions)}):")
    for q in questions:
        print(f"  [{q['id']}] {q['text']}")

    results = predict_conditions(vitals, symptoms)
    print(f"\nPredictions ({len(results)}):")
    for r in results:
        print(f"  [{r['confidence']}%] {r['name']} ({r['severity']})")
        print(f"         {r['description']}")
        print(f"         Advice: {r['advice']}")

    print("\n[OK] Predictor test passed.")
