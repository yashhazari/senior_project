from data_process import *
import pandas as pd

"""
This python file holds helpful calculation and creation of data structures used by the solver.

The data structures are then used to create a couple of the constraints

"""


# Dictionary of sections that conflict with eachother based on their time
conflicting_time_sections_dict = {}

# Dictionary of sections from ALL and GR that conflict with eachother
conflicting_location_sections = {}

"""
This function is a helper function that creates a dictionary of lists that contains conflicting sections.

So a professor is unable to teach sections under the same list as it would break a hard constraint.
"""
def find_time_sections(sections_dataframe):
    for day in range(5):
        for hour in range(13):
            key = str(day) + '_' + str(hour)
            conflicting_time_sections_dict[key] = []
            conflicting_location_sections[key] = [[],[]]

    for index, row in sections_dataframe.iterrows():
        row_bitstring = row["Time"]
        row_location = row["Campus"]

        if len(row_bitstring) == 18:
            add_section_to_time_dictionary(row_bitstring,index)
            add_section_to_location_dictionary(row_bitstring,index,row_location)


        elif len(row_bitstring) == 36:
            add_section_to_time_dictionary(row_bitstring[0:18],index)
            add_section_to_time_dictionary(row_bitstring[18:],index)

            add_section_to_location_dictionary(row_bitstring[0:18],index,row_location)
            add_section_to_location_dictionary(row_bitstring[18:],index,row_location)

        else:
            pass

    conflicting_location_pairs = get_conflicting_pairs()

    return conflicting_time_sections_dict, conflicting_location_pairs

# Function that puts the section in its correct time container in the dictionary
def add_section_to_time_dictionary(bitstring,index):
    days = []
    hours = []

    for index_of_bitstring in range(5):
        if bitstring[index_of_bitstring] == '1':
            days.append(index_of_bitstring)

    for index_of_bitstring in range(13):
        if bitstring[index_of_bitstring + 5] == '1':
            hours.append(index_of_bitstring)

    for day in days:
        for hour in hours:
            key = str(day) + '_' + str(hour)
            conflicting_time_sections_dict[key].append(index)

"""
The goal of this function is to group sections into the location dictionary. The location
dictionary has keys that represent the day_hour of the class. The values of the keys
are two lists, one list is for Allendale and the other is Grand Rapids classes. The
important thing is that the constraint we'll add to the solver is that classes from
one list cannot be taught along a class in the other list.

There is a location constraint when there isn't an hour between classes from an Allendale
class and a Grand Rapids class, so this function has different cases if the current section
is an Allendale class or a Grand Rapids class.

bitstring - represents the time/date of the class
index - represents the data row of the section
location - represents the campus location for the class (No Location, Allendale, Grand Rapids)
"""
def add_section_to_location_dictionary(bitstring,index,location):
    if location == "No Location":
        return

    days = []
    hours = []

    for index_of_bitstring in range(5):
        if bitstring[index_of_bitstring] == '1':
            days.append(index_of_bitstring)

    for index_of_bitstring in range(13):
        if bitstring[index_of_bitstring + 5] == '1':
            hours.append(index_of_bitstring)

    if location == "Allendale":
        for day in days:
            for hour in hours:
                    key = str(day) + '_' + str(hour)
                    conflicting_location_sections[key][0].append(index)

    else:
        first_hour = hours[0]
        last_hour = hours[-1]

        for day in days:
            if first_hour > 0:
                key = str(day) + '_' + str(first_hour-1)
                conflicting_location_sections[key][1].append(index)

            if last_hour < 12:
                key = str(day) + '_' + str(last_hour+1)
                conflicting_location_sections[key][1].append(index)

"""
This function uses the other functions to pair
courses that conflict with each other due to 
location/travel times.
"""
def get_conflicting_pairs():
    conflicting_location_pairs = {(x,y)
                                  for key in conflicting_location_sections
                                  for x in conflicting_location_sections[key][0]
                                  for y in conflicting_location_sections[key][1]}

    return conflicting_location_pairs

"""
This function builds a weighted matrix [professor][section] based on course preferences.

Reward values are assigned to professors when they are provided their course preference based
on the preference priority/order. (Most priority to less priority)
"""
def create_prof_preference_matrix(section_dataframe, professor_dataframe):
    # Detect the section identifier column dynamically and possible_courses identifier
    possible_section_cols = ["Course_Num", "Section", "Course", "course_and_section"]
    section_col = next((c for c in possible_section_cols if c in section_dataframe.columns), None)
    if section_col is None:
        raise KeyError(f"No course identifier column found. Columns: {list(section_dataframe.columns)}")
    
    if "possible_courses" not in professor_dataframe.columns:
        raise KeyError(f"'possible_courses' column not found in professor preferences file. Columns: {list(professor_dataframe.columns)}")
    
    section_list = section_dataframe[section_col].astype(str).tolist()
    prof_pref_list = professor_dataframe["possible_courses"].astype(str).tolist()

    pref_list = [prefs.split(",") for prefs in prof_pref_list]

    # Dictionary of Course Numbers as the key and their locations/indices in section_dataframe as the value
    section_dict = {section: [] for section in section_list}
    for section_index in range(len(section_list)):
        section_dict[section_list[section_index]].append(section_index)

    pref_matrix = [[0] * len(section_list) for _ in range(len(prof_pref_list))]

    # Build preference matrix with priority weighting
    for prof_index, preferences in enumerate(pref_list):
        total = len(preferences)
        for pref_index, pref in enumerate(preferences):
            if pref in section_dict:
                    location_list = section_dict[pref]
                    for location in location_list:
                        # Calculation of reward value where first preferences have more priority
                        if pref_index < 5:
                            reward_value = 1 - (pref_index * 0.2)
                        else:
                            reward_value = 0.1

                        pref_matrix[prof_index][location] = reward_value

    return pref_matrix

# Returns preset assignments already in the csv for the solver
def return_preassigned_instructor_data(section_df, professor_df):
    pre_assigned_sections = []
    professor_dict = {str(professor_name):professor_index for professor_index,professor_name in enumerate(professor_df["name"])}

    for index, row in section_df.iterrows():
        assigned_prof = row["Instructor(s)"]
        if assigned_prof != "UNASSIGNED" or assigned_prof != "ADJUNCT" or not assigned_prof.isnull():
            if assigned_prof in professor_dict:
                pre_assigned_sections.append((professor_dict[assigned_prof],index))

    return pre_assigned_sections

# Returns dictionary mapping of courses to section indices (Course Ex: CIS 163 | Section Ex: CIS 163 - 01)
def create_course_to_section_mapping(section_df):
    courses = section_df["Course_Num"].unique()
    course_to_sections_mapping = {course: [] for course in courses}
    for index, row in section_df.iterrows():
        row_course = row["Course_Num"]
        course_to_sections_mapping[row_course].append(index)
    
    return course_to_sections_mapping