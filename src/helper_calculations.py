from data_process import *
import pandas as pd
import bisect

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
def create_prof_preference_matrix(section_dataframe, professor_dataframe):
    """
    Build a weighted matrix [professor][section] based on course preferences.
    Matches numeric course identifiers like 'CIS 263' ↔ '263 - 01'.
    """

    # Detect the section identifier column dynamically
    possible_section_cols = ["Course_Num", "Course and Section", "Section", "Course", "course_and_section"]
    section_col = next((c for c in possible_section_cols if c in section_dataframe.columns), None)
    if section_col is None:
        raise KeyError(f"No course identifier column found. Columns: {list(section_dataframe.columns)}")

    # Extract and normalize section identifiers
    def normalize_course(value):
        """Keep only digits (e.g. 'CIS 263' -> '263', '150 - 01' -> '150')."""
        value = str(value).upper()
        digits = "".join(ch for ch in value if ch.isdigit())
        return digits[:3] if len(digits) >= 3 else digits  # Only use the first 3 digits (course number)

    section_list = section_dataframe[section_col].astype(str).tolist()
    section_norms = [normalize_course(v) for v in section_list]

    # Extract professor preferences and normalize
    if "possible_courses" not in professor_dataframe.columns:
        raise KeyError(f"'possible_courses' column not found in professor preferences file. Columns: {list(professor_dataframe.columns)}")

    prof_pref_list = professor_dataframe["possible_courses"].astype(str).tolist()
    pref_list = [prefs.split(",") for prefs in prof_pref_list]

    # Initialize matrix
    pref_matrix = [[0] * len(section_list) for _ in range(len(prof_pref_list))]

    # Build preference matrix with priority weighting
    for prof_index, preferences in enumerate(pref_list):
        total = len(preferences)
        for pref_index, pref in enumerate(preferences):
            pref_norm = normalize_course(pref)
            for section_index, sect_norm in enumerate(section_norms):
                if pref_norm and pref_norm == sect_norm:
                    # Higher priority courses get higher scores
                    reward_value = (total - pref_index) / total
                    pref_matrix[prof_index][section_index] = reward_value

    return pref_matrix

