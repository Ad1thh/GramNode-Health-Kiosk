import sqlite3

conn = sqlite3.connect('backend/gramnode.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()

print("=== PATIENTS ===")
c.execute("SELECT * FROM patients")
for p in c.fetchall():
    print(f"  ID={p['id']}  UID={p['uid']}  Name={p['name']}  Age={p['age']}  Gender={p['gender']}  Village={p['village']}")

print("\n=== VISITS ===")
c.execute("SELECT v.id, p.name, v.heart_rate, v.temperature, v.spo2, v.mews_score, v.risk_level, v.created_at FROM visits v JOIN patients p ON v.patient_id=p.id ORDER BY v.created_at DESC")
for v in c.fetchall():
    print(f"  {v['created_at'][:16]}  {v['name']:15s}  HR={v['heart_rate']}  Temp={v['temperature']}  SpO2={v['spo2']}  MEWS={v['mews_score']}  {v['risk_level']}")

conn.close()
