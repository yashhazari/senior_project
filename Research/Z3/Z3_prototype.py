from z3 import *

courses = [
    {"id": "C1", "time": (9, 10), "location": "Allendale", "credits": 3},
    {"id": "C2", "time": (10, 11), "location": "Allendale", "credits": 3},
    {"id": "C3", "time": (11, 12), "location": "Pew", "credits": 3},
    {"id": "C4", "time": (12, 13), "location": "Health", "credits": 4},
    {"id": "C5", "time": (13, 14), "location": "Pew", "credits": 3},
    {"id": "C6", "time": (14, 15), "location": "Allendale", "credits": 3},
    {"id": "C7", "time": (15, 16), "location": "Health", "credits": 3},
    {"id": "C8", "time": (9, 11), "location": "Pew", "credits": 4},
    {"id": "C9", "time": (11, 12), "location": "Allendale", "credits": 3},
    {"id": "C10", "time": (12, 13), "location": "Health", "credits": 3},
]

professors = [
    {"id": "P1", "preferred_locations": ["Allendale"]},
    {"id": "P2", "preferred_locations": ["Pew", "Health"]},
    {"id": "P3", "preferred_locations": ["Allendale", "Pew"]},
]

solver = Optimize()

assign = {p["id"]: {c["id"]: Bool(f"{p['id']}_{c['id']}") for c in courses} for p in professors}

for c in courses:
    solver.add(Sum([If(assign[p["id"]][c["id"]], 1, 0) for p in professors]) == 1)

for p in professors:
    for c in courses:
        if c["location"] not in p["preferred_locations"]:
            solver.add_soft(Not(assign[p["id"]][c["id"]]), weight=5)

if solver.check() == sat:
    model = solver.model()
    for p in professors:
        assigned = [c["id"] for c in courses if model.eval(assign[p["id"]][c["id"]])]
        print(f"{p['id']} teaches: {assigned}")
else:
    print("No solution found")

