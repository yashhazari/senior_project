import pandas as pd

def process_csv_sections():
    dataframe = pd.read_csv("src/csv_files/sections.csv")

    # Get rid of duplicate classes
    dataframe.drop_duplicates(inplace = True)

    # Get rid of courses that have been cancelled based on Seats available
    indices_of_closed_sections = dataframe[dataframe['Seats Available'] == 'Closed'].index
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

    
    """
    Creation of a new column called campus to help with location constraint
    
    Goes through each of the rows and uses the calculate_campus function to determine
    the value for the Campus section.
    """
    dataframe["Campus"] = dataframe.apply(calculate_campus, axis = 1)

    dataframe = dataframe.reset_index(drop =True)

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
Processes the teaching preferences csv for the list of professors and number of sections they'll teach
"""
def process_csv_professors():
    dataframe = pd.read_csv("src/csv_files/teaching_prefs.csv")

    # Get rid of professors who are not teaching any sections
    indices_of_professors_with_no_sections = dataframe[dataframe['max_sections'] == 0].index
    dataframe.drop(indices_of_professors_with_no_sections, inplace = True)

    dataframe = dataframe.reset_index(drop =True)

    return dataframe

def print_section_dataframe():
     print(process_csv_sections())

def print_professor_dataframe():
     print(process_csv_professors())


