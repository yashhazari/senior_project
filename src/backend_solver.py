import pandas as pd
from ortools.sat.python import cp_model
from data_process import process_csv_files, process_solution_download_output
from helper_calculations import find_time_sections, create_prof_preference_matrix, return_preassigned_instructor_data, create_course_to_section_mapping


"""
This file is the primary file that OR Tools is used.
The functions within this file are used to compute
the automatic scheduler from the input files.
"""

"""
This function is where all of the OR Tools computation
is done.  There are sections to it, but due to routing
the app to do all of the computation after one button
press, it has to be routed to one spot.
"""
def backend_solver_compute(sections_path=None, prefs_path=None, output_path="result_output.xlsx"):

    backend_solver = backend_solver_obj(sections_path,prefs_path,output_path)
    backend_solver.run_model()
    output_path, frontend_df = backend_solver.output_assignment()
    return output_path, frontend_df 

class backend_solver_obj():
    def __init__(self, sections_path, prefs_path, output_path):

        # Dataframe variables
        self.section_dataframe, self.professor_dataframe = process_csv_files(sections_path,prefs_path)

        # Data variables
        self.num_sections = len(self.section_dataframe)
        self.num_professors = len(self.professor_dataframe)
        self.all_sections = range(self.num_sections)
        self.all_professors = range(self.num_professors)

        # Computed Helper Data Structures
        self.conflicting_time_sections_dict, self.conflicting_location_pairs = find_time_sections(self.section_dataframe)
        self.pref_matrix = create_prof_preference_matrix(self.section_dataframe, self.professor_dataframe)
        self.preassigned_classes = return_preassigned_instructor_data(self.section_dataframe, self.professor_dataframe)
        self.course_to_section_mapping = create_course_to_section_mapping(self.section_dataframe)

        # Flag that when enabled, will run the model with relaxed constraints to find a close solution
        self.fail_safe = False

        self.solver = None
        self.schedule = None

        # Paths of files
        self.sections_path = sections_path
        self.prefs_path = prefs_path
        self.output_path = output_path
    
    def run_model(self):
        # Creates the model
        model = cp_model.CpModel()

        # This creates a schedule assignment variable where schedule[(p,s)] equals 1 if professor 'p'
        # is assigned to section 's'
        self.schedule = {}
        for p in self.all_professors:
            for s in self.all_sections:
                self.schedule[(p, s)] = model.NewBoolVar(f"schedule_p{p}_s{s}")

        # This sections adds the constraint where a section needs to be assigned at most 1 professor
        for s in self.all_sections:
            model.AddAtMostOne(self.schedule[(p, s)] for p in self.all_professors)

        # Constraint that forces assignments already in the solver
        for preassigned_class in self.preassigned_classes:
            preassigned_prof = preassigned_class[0]
            preassigned_section = preassigned_class[1]
            model.add(self.schedule[(preassigned_prof,preassigned_section)] == 1)            

        # Maximum Sections Constraint and Objective variables(Preps,Classes Assigned)
        max_sections_index = self.professor_dataframe.columns.get_loc('max_sections')
        max_sections_assigned = []
        total_sections_assigned = []
        too_many_preps_assigned = []

        for p in self.all_professors:
            assigned = [self.schedule[(p, s)] for s in self.all_sections]
            num_assigned_sections = sum(assigned)
            max_num_sections = int(self.professor_dataframe.iloc[p,max_sections_index])

            # Limit teaching preps constraint (preps < 3)
            prof_course_prep_var = []
            for course in self.course_to_section_mapping:
                is_teaching_course_bool = model.NewBoolVar(f"p{p}_is_teaching_{course}")
                prof_course_amount = [self.schedule[(p, s)] for s in self.course_to_section_mapping[course]]

                model.Add(sum(prof_course_amount) > 0).OnlyEnforceIf(is_teaching_course_bool)
                model.Add(sum(prof_course_amount) == 0).OnlyEnforceIf(~is_teaching_course_bool)
                prof_course_prep_var.append(is_teaching_course_bool)
            num_preps = sum(prof_course_prep_var)

            prof_many_preps_bool = model.NewBoolVar(f"p{p}_is_teaching_too_many_preps")
            model.Add(num_preps >= 3).OnlyEnforceIf(prof_many_preps_bool)
            model.Add(num_preps < 3).OnlyEnforceIf(~prof_many_preps_bool)

            too_many_preps_assigned.append(prof_many_preps_bool)

            # Fail safe constraint in case we can't find a solution with professors teaching their max sections
            if self.fail_safe:
                model.Add(num_assigned_sections <= max_num_sections)

                prof_at_max_sec_var = model.NewBoolVar(f"p{p}_is_at_max_sec")
                model.Add(num_assigned_sections == max_num_sections).OnlyEnforceIf(prof_at_max_sec_var)
                model.Add(num_assigned_sections < max_num_sections).OnlyEnforceIf(~prof_at_max_sec_var)

                max_sections_assigned.append(prof_at_max_sec_var)
                total_sections_assigned.append(num_assigned_sections)
            else:
                # Otherwise, make sure that professors get their required sections
                model.Add(num_assigned_sections == max_num_sections)

        # Time Constraint and Location Constraint
        for p in self.all_professors:
            for key in self.conflicting_time_sections_dict:
                conflicting_classes = [self.schedule[(p, idx)] for idx in self.conflicting_time_sections_dict[key]]
                model.AddAtMostOne(conflicting_classes)

            for conflicting_pair in self.conflicting_location_pairs:
                model.AddAtMostOne([self.schedule[(p,conflicting_pair[0])], self.schedule[(p,conflicting_pair[1])]])

        # Objective functions
        pref_obj = sum(
                    self.pref_matrix[p][s] * self.schedule[(p, s)]
                    for p in self.all_professors
                    for s in self.all_sections
                )
        
        prep_obj_punishment = sum(too_many_preps_assigned) * -5

        if not self.fail_safe:
            model.maximize(
                pref_obj + prep_obj_punishment
            )
        else:            
            max_sections_assigned_obj = sum(max_sections_assigned)
            total_sections_assigned_obj = sum(total_sections_assigned)

            model.maximize(
                (3*pref_obj) + max_sections_assigned_obj + total_sections_assigned_obj + prep_obj_punishment
            )


        # Creates the solver and solve.
        solver = cp_model.CpSolver()
        status = solver.Solve(model)

        if status == cp_model.FEASIBLE or status == cp_model.OPTIMAL:
            self.solver = solver
        else:
            # Rerun the model with a guaranteed solution that's close
            self.fail_safe = True
            self.run_model()

    def output_assignment(self):
        # Detect best-matching section name column
        possible_section_cols = ["Section Name", "Course and Section", "Section", "Course", "course_and_section"]
        section_col = next((c for c in possible_section_cols if c in self.section_dataframe.columns), None)
        if section_col is None:
            raise KeyError(
                f"None of the expected section name columns found. Columns present: {list(self.section_dataframe.columns)}"
            )
        # Detect best-matching professor name column
        possible_prof_cols = ["Professor Name", "Name", "Instructor", "name"]
        prof_col = next((c for c in possible_prof_cols if c in self.professor_dataframe.columns), None)
        if prof_col is None:
            raise KeyError(
                f"None of the expected professor name columns found. Columns present: {list(self.professor_dataframe.columns)}"
            )
        
        # Build assignment results
        prof_sec_assignment = []
        for s in self.all_sections:
            for p in self.all_professors:
                if self.solver.Value(self.schedule[(p, s)]) == 1:
                    prof_sec_assignment.append((p,s))

        # Statistics code below for getting stats about how well the solver ran
        # print("\nStatistics")
        # print(f"  - conflicts: {self.solver.num_conflicts}")
        # print(f"  - branches : {self.solver.num_branches}")
        # print(f"  - wall time: {self.solver.wall_time}s")

        result_df, frontend_df = process_solution_download_output(prof_sec_assignment,self.section_dataframe,self.professor_dataframe,self.sections_path)
        result_df.to_excel(self.output_path, index=False)
        return self.output_path, frontend_df
    
# --- Only used for testing backend_solver file independently from other files ---
if __name__ == "__main__":
    # backend_solver_compute()
    pass

