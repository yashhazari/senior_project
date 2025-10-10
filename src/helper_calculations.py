from data_process import *
import pandas as pd

conflicting_time_sections_dict = {}

"""
This function is a helper function that creates a dictionary of lists that contains conflicting sections.

So a professor is unable to teach sections under the same list as it would break a hard constraint.

"""
def find_time_sections():
    sections_dataframe = process_csv_sections()

    for day in range(5):
        for hour in range(13):
            key = str(day) + '_' + str(hour)
            conflicting_time_sections_dict[key] = []

    # Loop through each of the bit strings and based on their bits, put them

    for index,row in sections_dataframe.iterrows():
        row_bitstring = row["Time"]
        if len(row_bitstring) == 18:
            add_section_to_dictionary(row_bitstring,index)
            

        elif len(row_bitstring) == 36:
            add_section_to_dictionary(row_bitstring[0:18],index)
            add_section_to_dictionary(row_bitstring[18:],index)
        
        else:
            pass
    
    return conflicting_time_sections_dict
        
def add_section_to_dictionary(bitstring,index):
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
