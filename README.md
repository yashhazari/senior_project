# README

## Items That Must Be Installed

- Google OR Tools

- Pandas

- Flask

- Math

## Current Implementation Of Constraints & Warnings

- Time Constraint: Checks if a professor is assigned two classes with overlapping meeting times. Will produce a warning for Time Conflicts.

- Location Constraint: Checks if a professor has two classes at the same time at different locations. Will produce a warning for Location Conflicts.

- Overload & Underload Constraint: Checks if a  professor exceeds or doesnt exceed their sections limit of courses. Will produce a warning for either underload or overload. 

- Unassigned Sections Warning: Warning for when a section is unassigned.

- Preference Mismatch Warning: Warning for when a professor is assigned to a course that is not listed in their preferences that is found within the teaching preferences file. 

- Duplicate Assignment Warning: Warning when same professor and section appear twice in the table.

## Manual Edit Implementation

- Remove Professor: Edit that allows you to remove professor from section.

- Replace with ADJUNCT: Edit that allows you to replace a professor with ADJUNCT.

- Replace Professor (Dropdown list of professors): Edit that allows you to replace a professor with a different one. 

- Undo Button: Allows you to undo last made change.

- Undo to Initial Button: Allows you to revert back to origing computation that the solver produced. 

- Ranked Warnings: Red, Yellow, and Blue, bordered blocks that say what rank each warning is. 


## Future Work

- Remove the credit hours switch from checking sections

- Rework credits for lab courses

- Add constraints/professor preferences

- Use of previous semesters

## Google OR Tools Info

(insert info here)


## Deployment Info

The website is deployed to the site https://profpair.onrender.com using Render's free deployment option.  The computational power for the free version is highly limited, so if more CPU is required, the plan will need to be upgraded to a paid version.  All of the files required for deploying using render can be found in the render_development folder of the repository.  Any time a commit is made to the "stable" branch, the deployed site will automatically update (may take some time, but usually quite fast).

## Git Management System

Our git workflow consists of 5 main branches:

- Stable: Finalized code that produces a working output. 

- Approved: Code that has been approved by a second member of the team (one who didn't work on it), but hasn't been approved by the client yet.

- Development: Where all of the code first goes to be tested and worked on.

- Documentation: Branch for all commenting and document work in the code repository.

- Enhancement: Branch for testing and reviewing specific sections of code. 
