import pandas as pd
import re
"""
This file is for processing and sorting through
input data, the uploaded files, and putting them
in a format easier to be processed and parsed 
through by the OR tools solver, and our other
functions.
"""

"""
Function that returns filtered dataframes for the solver.

IMPORTANT:
Since this function controls what goes into the solver,
any rows/sections/professors that are filtered out of processing
will not be included in the computing assignment. This could leave
into unexpected behaviors if this is not kept in mind. 

Check the processing functions to see what rows are filtered out.

"""
def process_csv_files(sections_path,pref_path):
    section_df, removed_df = process_csv_sections(sections_path)
    professors_df = process_csv_professors(removed_df,pref_path)
    return section_df,professors_df

"""
Function that returns two section dataframes: One given to the user
when the user downloads the assignment and one to be displayed for
the frontend table.

-The downloaded dataframe has the original columns, drops duplicate
sections, and applies the assignment from the solver.

-The frontend dataframe starts from the downloaded dataframe and cuts
down and renames columns.

"""
def process_solution_download_output(prof_sec_assignment, section_df, professor_df, sections_file_path=None):
    sections_path = sections_file_path or "src/csv_files/sections.csv"
    section_df_output = pd.read_csv(sections_path)

    section_df_output.drop_duplicates(inplace=True)
    section_df_output = section_df_output.reset_index(drop=True)

    for assignment_index, assignment in enumerate(prof_sec_assignment):
        professor_idx,section_idx = assignment

        professor_name_column_index = professor_df.columns.get_loc('name')
        professor_name = professor_df.iloc[professor_idx,professor_name_column_index]

        original_section_idx = section_df.iloc[section_idx,section_df.columns.get_loc('index')]
        instructor_column_index = section_df_output.columns.get_loc('Instructor(s)')

        section_df_output.iloc[original_section_idx,instructor_column_index] = professor_name
    

    section_df_output = section_df_output[
        (section_df_output['Seats Available'] != 'Canceled')
    ]

    download_output = section_df_output.copy(deep=True)

    # Data processing for frontend output to make it look nice
    frontend_output = process_frontend_output(section_df_output)
    return download_output, frontend_output

def process_frontend_output(section_df):
    # Drop Unneccesary Columns
    drop_cols = [
        "Crn", "Start/End", "Session", "Sched type", "Limit",
        "Wait Cap", "Wait Cnt", "Notes", "Seats Available", "Enrolled", "Building/Room"
    ]
    for col in drop_cols:
        if col in section_df.columns:
            section_df.drop(col, axis=1, inplace=True)

    # Rename columns
    section_df = section_df.rename(columns={"Course and Section": "Section", "Inst Type": "Type", "Camp Code": "Campus", "Crd Hrs": "Credits", 
                                            "Days/Times": "Times", "Instructor(s)": "Assigned Professor"})

    section_df["Assigned Professor"] = section_df["Assigned Professor"].fillna("UNASSIGNED")
    section_df = section_df.reset_index(drop=True)
    return section_df

"""
This function processes the inputted sections
csv file that the user uploads by cleaning up rows and
adding columns to help with the solver.

The clean up includes:
-Filtering out duplicate classes

-Filtering out classes that have 'Cancelled' in the 'Seats Available' column

-Filters out specific sections that the solver shouldn't be concerned with
(classes with 99,685,692,695,696,693,690,490)

"""
def process_csv_sections(file_path=None):
    path = file_path or "src/csv_files/sections.csv"
    dataframe = pd.read_csv(path)

    # Get rid of duplicate classes
    dataframe.drop_duplicates(inplace=True)
    dataframe = dataframe.reset_index(drop=True)

    # Filter out canceled courses
    mask_canceled = (dataframe['Seats Available'] == 'Canceled')
    canceled_courses_df = dataframe[mask_canceled]
    dataframe = dataframe[~mask_canceled]

    # Get rid of specific sections that don't need assignment
    mask_of_unassigned_sections = dataframe["Course and Section"].str.contains(
        '99|685|692|695|696|693|690|490', regex=True
    )
    unnecessary_sections_df = dataframe[mask_of_unassigned_sections]
    dataframe = dataframe[~mask_of_unassigned_sections]

    # Get rid of columns that won't help the solver (drop only if present)
    drop_cols = [
        "Crn", "Start/End", "Session", "Sched type", "Limit",
        "Wait Cap", "Wait Cnt", "Notes", "Seats Available", "Enrolled"
    ]
    for col in drop_cols:
        if col in dataframe.columns:
            dataframe.drop(col, axis=1, inplace=True)

    """
    Clean up days/times
    
    Some sections have different days/times depending on the week which ends up
    having a \r\n in the data. So this just loops over the dataframe to get rid of it

    Also, I had to get rid of some extra -'s in the text that made the days/times look
    strange.
    """
    dataframe["Days/Times"] = dataframe["Days/Times"].str.replace("\r\n", "")
    dataframe["Days/Times"] = dataframe["Days/Times"].str.replace(r'-(. )', r'\1', regex=True)
    dataframe["Days/Times"] = dataframe["Days/Times"].str.replace(r'(\d)([A-Z])', r'\1 \2', regex=True)

    dataframe["Time"] = dataframe.apply(calculate_date_bitstring, axis=1)

    """
    Creation of a new column called campus to help with location constraint
    
    Goes through each of the rows and uses the calculate_campus function to determine
    the value for the Campus section.
    """
    dataframe["Campus"] = dataframe.apply(calculate_campus, axis=1)

    # Get the course number of the course without the section
    dataframe["Course_Num"] = "CIS" + dataframe["Course and Section"].str[0:3]


    dataframe = dataframe.reset_index()
    removed_courses_df = pd.concat([canceled_courses_df, unnecessary_sections_df])

    return dataframe, removed_courses_df

"""
This functions cleans up the inputted professors csv by filtering out
professors who don't need anymore classes assigned to them and decrements
the max_sections value for sections already in the sections.csv.

Note:
Any preset assignments outside of the filtered out rows (removed_course_df) 
are handled later in the solver functions.

"""
def process_csv_professors(removed_course_df, file_path=None):
    path = file_path or "src/csv_files/teaching_prefs.csv"
    professor_df = pd.read_csv(path)

    # Decrements max_sections value if an instructor is already assigned a section with sections unrecognized in the solver
    professor_dict = {str(professor_name):professor_index for professor_index,professor_name in enumerate(professor_df["name"])}
    for instructor in removed_course_df["Instructor(s)"]:
        if instructor in professor_dict:
            professor_index = professor_dict[instructor]
            max_sections_index = professor_df.columns.get_loc('max_sections')
            professor_df.iloc[professor_index, max_sections_index] -= 1

    # Get rid of professors who are not planning to teach any sections
    professor_df = professor_df[professor_df['max_sections'] > 0].reset_index(drop=True)
        
    # Get rid of spaces in teacher preferences for easier conversion to list
    professor_df["possible_courses"] = professor_df["possible_courses"].str.replace(" ", "")

    return professor_df

"""
Custom case function to determine the campus of the section.

Used as a custom function for the apply function when creating the "Campus" column.
"""
def calculate_campus(row):

    if "ONLINE ASYNCH" in row["Building/Room"] or "OL" in row["Inst Type"]:
        return "No Location"

    elif row["Camp Code"] == "ALL":
        return "Allendale"
    
    else:
        return "Grand Rapids"


"""
Custom case function to represent the time of a section via a bit string.

Used as a custom function for the apply function when creating the "Time" Column

The first 5 bits represent the day (M T W R F)
Example:
10100 (represents that the classes are on Monday and Wednesday)

The Next 13 bits represent the time/hour that the section occupies starting from 8:00am / 0800
Example:
1110000000000 (Occupies the 8, 9, 10th hour / 8 - 10:50)

If the bitstring is larger than 17 bits, then that just means that there's a second class time.
"""
def calculate_date_bitstring(row):
    row_time_string = row["Days/Times"]

    number_amount = sum(c.isdigit() for c in row_time_string)
    if number_amount == 0:
        return "-"
    elif number_amount < 9:
        first_5_bits = helper_calculate_first_5_bits(row_time_string)
        last_13_bits = helper_calculate_last_13_bits(row_time_string)
        return first_5_bits + last_13_bits
    else:
        # This code is reached when there are multiple dates, meaning we'll have to have a 36 bit string
        reg_expr = r'\d '
        find_seperation_of_dates = re.search(reg_expr, row["Days/Times"])
        index_of_seperate_dates = find_seperation_of_dates.start()

        first_date = row_time_string[0:index_of_seperate_dates+1]
        first_date_first_5_bits = helper_calculate_first_5_bits(first_date)
        first_date_last_13_bits = helper_calculate_last_13_bits(first_date)

        second_date = row_time_string[index_of_seperate_dates+1:]
        second_date_first_5_bits = helper_calculate_first_5_bits(second_date)
        second_date_last_13_bits = helper_calculate_last_13_bits(second_date)

        return first_date_first_5_bits + first_date_last_13_bits + second_date_first_5_bits + second_date_last_13_bits

"""
This function is for placing 1 bits in any
days that the course meets in person.  So 
the first bit is a 1 if it meets Mondays, and
any other days the class meets Mon - Fri.
"""
def helper_calculate_first_5_bits(row_time_string):
    first_5_bits = 0b00000
    time_string_length = len(row_time_string)

    # Loop that calculates the first 5 bits
    for index in range(time_string_length):
        if row_time_string[index] == "M":
            first_5_bits = first_5_bits | 0b10000

        elif row_time_string[index] == "T":
            first_5_bits = first_5_bits | 0b01000

        elif row_time_string[index] == "W":
            first_5_bits = first_5_bits | 0b00100

        elif row_time_string[index] == "R":
            first_5_bits = first_5_bits | 0b00010

        elif row_time_string[index] == "F":
            first_5_bits = first_5_bits | 0b00001

    first_5_bits = bin(first_5_bits)[2:].zfill(5)
    return first_5_bits

"""
This function is similar to the previous 
function for calculating the days; except, this
function calculates the hours that the class is
occurring at.  

So if a class goes from 8am - 9am,
the 1st bit of the 13 bits, would be a 1.
"""
def helper_calculate_last_13_bits(row_time_string):
    time_string_length = len(row_time_string)

    start_hour = int(row_time_string[time_string_length - 9 : time_string_length - 7])
    end_hour = int(row_time_string[time_string_length - 4 : time_string_length - 2])

    start_hour -= 8
    end_hour -= 8

    ones_amount = (end_hour - start_hour) + 1
    last_13_bits = ('0' * start_hour) + ('1' * ones_amount) + ('0' * (13 - (start_hour + ones_amount)))

    return last_13_bits

"""
This function takes the dataframe that was edited by the user
and replaces the instructors column to the download output in order to save
manual edit changes.
"""
def merge_edited_changes(dataframe,result_path="result_output.csv"):
    download_output_df = pd.read_csv(result_path)
    download_output_df["Instructor(s)"] = dataframe["Assigned Professor"]
    download_output_df.to_csv(result_path, index=False)


"""
Processes the csv professors for the manual edits file.

The same function as process_csv_professors, except it doesn't decrement values in
max_sections.
"""
def process_csv_professors_manual_edits(file_path=None):
    path = file_path or "src/csv_files/teaching_prefs.csv"
    professor_df = pd.read_csv(path)

    # Get rid of professors who are not planning to teach any sections
    professor_df = professor_df[professor_df['max_sections'] > 0].reset_index(drop=True)
        
    # Get rid of spaces in teacher preferences for easier conversion to list
    professor_df["possible_courses"] = professor_df["possible_courses"].str.replace(" ", "")

    return professor_df

"""
This function is helpful for printing the sections dataframe
going into the solver.
"""
def print_section_dataframe():
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 1000)
    pd.set_option('display.max_colwidth', None)
    print(process_csv_sections()[0])

"""
This function is helpful for printing the professors dataframe
going into the solver.
"""
def print_professor_dataframe():
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 1000)
    pd.set_option('display.max_colwidth', None)
    print(process_csv_professors(process_csv_sections()))
    