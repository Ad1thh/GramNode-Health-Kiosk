import sqlite3

conn = sqlite3.connect('backend/gramnode.db')
c = conn.cursor()

uids = ['F3777014', 'ABCD1234']

c.execute("DELETE FROM visits WHERE patient_id IN (SELECT id FROM patients WHERE uid IN (?,?))", uids)
c.execute("DELETE FROM patients WHERE uid IN (?,?)", uids)
conn.commit()

print("Deleted. Remaining patients:")
c.execute("SELECT uid, name FROM patients")
for r in c.fetchall():
    print(f"  {r[0]} - {r[1]}")
if not c.fetchone():
    print("  (none)")
conn.close()
