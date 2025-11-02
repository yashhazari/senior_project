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


def get_conflicting_pairs():
    conflicting_location_pairs = {(x,y)
                                  for key in conflicting_location_sections
                                  for x in conflicting_location_sections[key][0]
                                  for y in conflicting_location_sections[key][1]}

    return conflicting_location_pairs


def create_prof_preference_matrix(section_dataframe, professor_dataframe):
    section_list = section_dataframe["Course_Num"].tolist()
    prof_pref_list = professor_dataframe["possible_courses"].tolist()

    pref_list = [preferences.split(',') for preferences in prof_pref_list]

    pref_matrix = [[0] * len(section_list) for x in range(len(prof_pref_list))]

    section_dict = {section: [] for section in section_list}
    for section_index in range(len(section_list)):
        section_dict[section_list[section_index]].append(section_index)
    

    for prof_index in range(len(pref_list)):
        for preference_index,preference in enumerate(pref_list[prof_index]):
            if preference in section_dict:
                location_list = section_dict[preference]

                # Calculation of reward value based on priority of preferred class
                num_prof_pref = len(pref_list[prof_index])
                reward_value = (num_prof_pref - preference_index) / num_prof_pref

                for location in location_list:
                    # print(f"{professor_dataframe.iloc[prof_index,0]} wants class {preference} at index {location}")
                    pref_matrix[prof_index][location] = reward_value
            
    return pref_matrix
