from ortools.sat.python import cp_model
from typing import Union

# Data variables
num_sections = 10
num_teachers = 7
all_sections = range(num_sections)
all_teachers = range(num_teachers)
section_requests = [
    [0, 0, 0, 0, 0, 1, 0, 0, 0, 0],
    [0, 0, 0, 1, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 0, 0, 0, 1],
    [0, 1, 0, 0, 1, 1, 0, 0, 1, 0],
    [1, 0, 1, 0, 0, 0, 0, 0, 1, 1],
    [0, 0, 0, 1, 0, 1, 0, 0, 0, 0],
    [1, 0, 0, 0, 1, 0, 0, 0, 0, 0]
]

# Creates the model
model = cp_model.CpModel()

# This creates a schedule assignment variable where schedule[(t,s)] equals 1 if teacher 't' is assigned to section 's'
schedule = {}
for t in all_teachers:
    for s in all_sections:
        schedule[(t, s)] = model.new_bool_var(f"schedule_t{t}_s{s}")



# This sections adds the constraint where a section needs to be assigned 1 teacher
for s in all_sections:
    model.add_exactly_one(schedule[(t, s)] for t in all_teachers)

# Distribute the sections to teachers evenly
min_sections_per_teacher = num_sections // num_teachers
if num_sections % num_teachers == 0:
    max_sections_per_teacher = min_sections_per_teacher
else:
    max_sections_per_teacher = min_sections_per_teacher + 1

for t in all_teachers:
    sections_assigned: Union[cp_model.LinearExpr, int] = 0
    for s in all_sections:
        sections_assigned += schedule[(t,s)]
    model.add(min_sections_per_teacher <= sections_assigned)
    model.add(sections_assigned <= max_sections_per_teacher)

model.maximize(
    sum(
        section_requests[t][s] * schedule[(t,s)]
        for t in all_teachers
        for s in all_sections
    )
)



# Creates the solver and solve.
solver = cp_model.CpSolver()
status = solver.solve(model)

if status == cp_model.OPTIMAL:
    print("Solution:")

    for t in all_teachers:
        for s in all_sections:
            if solver.value(schedule[(t, s)]) == 1:
                if section_requests[t][s] == 1:
                    print("Teacher", t, "assigned for section", s, "(requested).")
                else:
                    print("Teacher", t, "assigned for section", s, "(not requested).")
    print()
    print(
        f"Number of section requests met = {solver.objective_value}",
        f"(out of {num_sections})",
    )
else:
    print("No optimal solution found !")

# Statistics.
print("\nStatistics")
print(f"  - conflicts: {solver.num_conflicts}")
print(f"  - branches : {solver.num_branches}")
print(f"  - wall time: {solver.wall_time}s")
