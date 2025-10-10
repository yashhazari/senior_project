import pandas as pd
import re

def process_csv_sections():
    dataframe = pd.read_csv("src/csv_files/sections.csv")

    # Get rid of duplicate classes
    dataframe.drop_duplicates(inplace = True)

    # Get rid of courses that have been hidden or cancelled based on Seats available
    indices_of_closed_sections = dataframe[dataframe['Seats Available'] == 'Hidden'].index
    dataframe.drop(indices_of_closed_sections, inplace = True)

    indices_of_cancelled_sections = dataframe[dataframe['Seats Available'] == 'Canceled'].index
    dataframe.drop(indices_of_cancelled_sections, inplace = True)


    # Get rid of specific sections that don't need assignment
    mask_of_unassigned_sections = (
        dataframe["Course and Section"].str.contains('99') |
        dataframe["Course and Section"].str.contains('685') |
        dataframe["Course and Section"].str.contains('692') |
        dataframe["Course and Section"].str.contains('695') |
        dataframe["Course and Section"].str.contains('696') |
        dataframe["Course and Section"].str.contains('693') |
        dataframe["Course and Section"].str.contains('690') |
        dataframe["Course and Section"].str.contains('490') 
    )

    dataframe.drop(dataframe[mask_of_unassigned_sections].index, inplace = True)

    # Get rid of columns that won't help the solver
    dataframe.drop("Crn", axis=1, inplace=True)
    dataframe.drop('Camp Code',axis=1,inplace=True)
    dataframe.drop('Start/End',axis=1,inplace=True)
    dataframe.drop('Session',axis=1,inplace=True)
    dataframe.drop('Sched type',axis=1,inplace=True)
    dataframe.drop('Limit',axis=1,inplace=True)
    dataframe.drop('Wait Cap',axis=1,inplace=True)
    dataframe.drop('Wait Cnt',axis=1,inplace=True)
    dataframe.drop('Instructor(s)',axis=1,inplace=True)
    dataframe.drop('Notes',axis=1,inplace=True)
    dataframe.drop('Seats Available',axis=1,inplace=True)
    dataframe.drop('Enrolled',axis=1,inplace=True)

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

    dataframe["Time"] = dataframe.apply(calculate_date_bitstring, axis = 1)

    # dataframe["Date Bitstring"]

    """
    Creation of a new column called campus to help with location constraint
    
    Goes through each of the rows and uses the calculate_campus function to determine
    the value for the Campus section.
    """
    dataframe["Campus"] = dataframe.apply(calculate_campus, axis = 1)

    dataframe = dataframe.reset_index()

    return dataframe

"""
Custom case function to determine the campus of the section.

Used as a custom function for the apply function when creating the "Campus" column.
"""
def calculate_campus(row):
    if "MAK" in row["Building/Room"]:
        return "Allendale"
    
    elif "ONLINE ASYNCH" in row["Building/Room"] or "OL" in row["Inst Type"]:
        return "No Location"
        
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
Processes the teaching preferences csv for the list of professors and number of sections they'll teach
"""
def process_csv_professors():
    dataframe = pd.read_csv("src/csv_files/teaching_prefs.csv")

    # Get rid of professors who are not teaching any sections
    indices_of_professors_with_no_sections = dataframe[dataframe['max_sections'] == 0].index
    dataframe.drop(indices_of_professors_with_no_sections, inplace = True)

    dataframe = dataframe.reset_index()

    return dataframe

def process_solution(prof_sec_assignment, professor_dataframe, section_dataframe):
    original_sect_dataframe = pd.read_csv("src/csv_files/sections.csv")
    original_sect_dataframe['Instructor(s)'] = "Unassigned"

    original_sect_dataframe.rename(columns = {'Instructor(s)': 'Assigned Instructor'}, inplace = True)

    for professor, section in prof_sec_assignment:
        name_of_professor = professor_dataframe.iloc[professor,1]
        section_index = section_dataframe.iloc[section,0]
        original_sect_dataframe.iloc[section_index,15] = name_of_professor

    return original_sect_dataframe



def print_section_dataframe():
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 1000)
    pd.set_option('display.max_colwidth', None)
    print(process_csv_sections())

def print_professor_dataframe():
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 1000)
    pd.set_option('display.max_colwidth', None)
    print(process_csv_professors())

    