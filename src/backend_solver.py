import pandas as pd
from ortools.sat.python import cp_model
from data_process import process_csv_files, process_solution_download_output, process_frontend_output
from helper_calculations import find_time_sections, create_prof_preference_matrix

"""
This file is the primary file that OR Tools is used.
The functions within this file are used to compute
the automatic scheduler from the input files.
"""

"""
THis function is where all of the OR Tools computation
is done.  There are sections to it, but due to routing
the app to do all of the computation after one button
press, it has to be routed to one spot.
"""
def backend_solver_compute(sections_path=None, prefs_path=None, output_path="result_output.xlsx"):
    # Dataframe variables
    section_dataframe, professor_dataframe = process_csv_files(sections_path,prefs_path)

    # Data variables
    num_sections = len(section_dataframe)
    num_professors = len(professor_dataframe)
    all_sections = range(num_sections)
    all_professors = range(num_professors)

    conflicting_time_sections_dict, conflicting_location_pairs = find_time_sections(section_dataframe)

    pref_matrix = create_prof_preference_matrix(section_dataframe, professor_dataframe)


    # Creates the model
    model = cp_model.CpModel()

    # This creates a schedule assignment variable where schedule[(p,s)] equals 1 if professor 'p'
    # is assigned to section 's'
    schedule = {}
    for p in all_professors:
        for s in all_sections:
            schedule[(p, s)] = model.NewBoolVar(f"schedule_p{p}_s{s}")

    # This sections adds the constraint where a section needs to be assigned at most 1 professor
    for s in all_sections:
        model.AddAtMostOne(schedule[(p, s)] for p in all_professors)

    max_sections_index = professor_dataframe.columns.get_loc('max_sections')
    # Maximum Sections Constraint
    for p in all_professors:
        assigned = [schedule[(p, s)] for s in all_sections]
        max_num_sections = int(professor_dataframe.iloc[p,max_sections_index])
        model.Add(sum(assigned) == max_num_sections)

    # Time Constraint and Location Constraint
    for p in all_professors:
        for key in conflicting_time_sections_dict:
            conflicting_classes = [schedule[(p, idx)] for idx in conflicting_time_sections_dict[key]]
            model.AddAtMostOne(conflicting_classes)

        for conflicting_pair in conflicting_location_pairs:
            model.AddAtMostOne([schedule[(p,conflicting_pair[0])], schedule[(p,conflicting_pair[1])]])


    model.maximize(
        sum(
            pref_matrix[p][s] * schedule[(p, s)]
            for p in all_professors
            for s in all_sections
        )
    )

    # Creates the solver and solve.
    solver = cp_model.CpSolver()
    status = solver.Solve(model)

    # Detect best-matching section name column
    possible_section_cols = ["Section Name", "Course and Section", "Section", "Course", "course_and_section"]
    section_col = next((c for c in possible_section_cols if c in section_dataframe.columns), None)
    if section_col is None:
        raise KeyError(
            f"None of the expected section name columns found. Columns present: {list(section_dataframe.columns)}"
        )
    # Detect best-matching professor name column
    possible_prof_cols = ["Professor Name", "Name", "Instructor", "name"]
    prof_col = next((c for c in possible_prof_cols if c in professor_dataframe.columns), None)
    if prof_col is None:
        raise KeyError(
            f"None of the expected professor name columns found. Columns present: {list(professor_dataframe.columns)}"
        )
    
    results = []

    # Build assignment results
    # if status == cp_model.FEASIBLE or status == cp_model.OPTIMAL:
    #     for s in all_sections:
    #         unassigned_section = True
    #         for p in all_professors:
    #             if solver.Value(schedule[(p, s)]) == 1:
    #                 results.append({
    #                     "Section": section_dataframe.iloc[s][section_col],
    #                     "Assigned Professor": professor_dataframe.iloc[p][prof_col]
    #                 })
    #                 unassigned_section = False
            
    #         if unassigned_section:
    #             results.append({
    #                 "Section": section_dataframe.iloc[s][section_col],
    #                 "Assigned Professor": "UNASSIGNED"
    #             })

    if status == cp_model.FEASIBLE or status == cp_model.OPTIMAL:
        prof_sec_assignment = []
        for s in all_sections:
            for p in all_professors:
                if solver.Value(schedule[(p, s)]) == 1:
                    prof_sec_assignment.append((p,s))
    

    # Statistics code below for getting stats about how well the solver ran
    # print("\nStatistics")
    # print(f"  - conflicts: {solver.num_conflicts}")
    # print(f"  - branches : {solver.num_branches}")
    # print(f"  - wall time: {solver.wall_time}s")

    # Export results
    result_df, frontend_df = process_solution_download_output(prof_sec_assignment,section_dataframe,professor_dataframe,sections_path)
    result_df.to_excel(output_path, index=False)
    return output_path, frontend_df

# --- Only used for testing backend_solver file independently from other files ---
if __name__ == "__main__":
    backend_solver_compute()
    pass

