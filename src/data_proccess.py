import pandas as pd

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
    dataframe["Course and Section"].str.contains('690') 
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



print(dataframe.to_string()) 