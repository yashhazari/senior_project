from ortools.sat.python import cp_model
from data_process import *
import pandas as pd
from helper_calculations import find_time_sections

def backend_solver_compute():
    # Dataframe variables
    section_dataframe = process_csv_sections()
    professor_dataframe = process_csv_professors()

    # Data variables
    num_sections = len(section_dataframe)
    num_professors = len(professor_dataframe)
    all_sections = range(num_sections)
    all_professors = range(num_professors)

    conflicting_time_sections_dict = find_time_sections()


    # Creates the model
    model = cp_model.CpModel()

    # This creates a schedule assignment variable where schedule[(p,s)] equals 1 if professor 'p' is assigned to section 's'
    schedule = {}
    for p in all_professors:
        for s in all_sections:
            schedule[(p, s)] = model.new_bool_var(f"schedule_p{p}_s{s}")



    # This sections adds the constraint where a section needs to be assigned 1 professor
    for s in all_sections:
        model.add_exactly_one(schedule[(p, s)] for p in all_professors)

    # Distribute the sections to professors evenly
    min_sections_per_teacher = num_sections // num_professors
    if num_sections % num_professors == 0:
        max_sections_per_teacher = min_sections_per_teacher
    else:
        max_sections_per_teacher = min_sections_per_teacher + 1

    # Equally Distribute Sections Constraint
    for p in all_professors:
        sections_assigned = []
        for s in all_sections:
            sections_assigned.append(schedule[(p, s)])
        model.add(min_sections_per_teacher <= sum(sections_assigned))
        model.add(sum(sections_assigned) <= max_sections_per_teacher)

    # Time Constraint
    for p in all_professors:
        for key in conflicting_time_sections_dict:
            conflicting_classes = [schedule[(p,index)] for index in conflicting_time_sections_dict[key]]
            model.AddAtMostOne(conflicting_classes)



    # Creates the solver and solve.
    solver = cp_model.CpSolver()
    status = solver.solve(model)

    if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
        print("Solution:")
        prof_sec_assignment = []
        for p in all_professors:
            for s in all_sections:
                if solver.value(schedule[(p, s)]) == 1:
                    # print(professor_dataframe.iloc[p,1], "assigned for section", section_dataframe.iloc[s,1])
                    prof_sec_assignment.append((p,s))
        
        solution_df = process_solution(prof_sec_assignment, professor_dataframe, section_dataframe)

        print()

        return solution_df

    else:
        print("No feasible solution found !")
        return

    

    # Statistics.
    # print("\nStatistics")
    # print(f"  - conflicts: {solver.num_conflicts}")
    # print(f"  - branches : {solver.num_branches}")
    # print(f"  - wall time: {solver.wall_time}s")
