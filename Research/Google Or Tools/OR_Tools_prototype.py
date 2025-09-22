from ortools.sat.python import cp_model
from typing import Union

# Data
num_sections = 10
num_teachers = 7

all_sections = range(num_sections)
all_teachers = range(num_teachers)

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
    sections_assigned = []
    for s in all_sections:
        sections_assigned.append(schedule[(t,s)])
    model.add(min_sections_per_teacher <= sum(sections_assigned))
    model.add(sum(sections_assigned) <= max_sections_per_teacher)

# Creates the solver and solve.
solver = cp_model.CpSolver()
solver.parameters.linearization_level = 0
# Enumerate all solutions.
solver.parameters.enumerate_all_solutions = True

# This class registers a callback function on the solver that will be at each solution
class TeachersPartialSolutionPrinter(cp_model.CpSolverSolutionCallback):
    def __init__(self,schedule, num_sections, num_teachers, limit):
        cp_model.CpSolverSolutionCallback.__init__(self)
        self._schedule = schedule
        self._num_sections = num_sections
        self._num_teachers = num_teachers
        self._solution_count = 0
        self._solution_limit = limit

    def on_solution_callback(self):
        self._solution_count += 1
        print(f"Solution {self._solution_count}")

        for t in range(self._num_teachers):
            is_working = False
            for s in range(self._num_sections):
                if self.value(self._schedule[(t,s)]):
                    is_working = True
                    print(f"  Teacher {t} works section {s}")
            # if not is_working:
            #     print(f"  Teacher {t} does not work")
        if self._solution_count >= self._solution_limit:
            print(f"Stop search after {self._solution_limit} solutions")
            self.stop_search()
    
    def solutionCount(self):
        return self._solution_count
    
# Display the first five solutions.
solution_limit = 5
solution_printer = TeachersPartialSolutionPrinter(
    schedule, num_sections, num_teachers, solution_limit
)

solver.solve(model, solution_printer)

# Statistics.
print("\nStatistics")
print(f"  - conflicts      : {solver.num_conflicts}")
print(f"  - branches       : {solver.num_branches}")
print(f"  - wall time      : {solver.wall_time} s")
print(f"  - solutions found: {solution_printer.solutionCount()}")
