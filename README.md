# README

## Items That Must Be Installed

- Google OR Tools

- Pandas

- Flask

- Math

## Current Implementation Of Constraints & Warnings

- Time Constraint: Prevents a solution where a professor is assigned two classes with overlapping meeting times. Will produce a warning for Time Conflicts.

- Location Constraint: Prevents a solution where a professor has two classes back to back on different campuses. Will produce a warning for Location Conflicts to ensure professors have enough time to travel between classes.

- Overload & Underload Constraint: Prioritizes a solution where professors teach their section limit. Will produce a warning when professors exceed or below their sections limit of courses. 

- Preference Mismatch Objective Function and Warning: Finds the best solution where professors are teaching their preferred classes, where their first listed classes have a higher reward value. Will produce a warning when a professor is assigned to a course that is not listed in their preferences that is found within the teaching preferences file. 

- Unassigned Sections Warning: Warning for when a section is unassigned.

- Duplicate Assignment Warning: Warning when same professor and section appear twice in the table.

## Manual Edit Implementation

- Remove Professor: Edit that allows you to remove professor from section.

- Replace with ADJUNCT: Edit that allows you to replace a professor with ADJUNCT.

- Replace Professor (Dropdown list of professors): Edit that allows you to replace a professor with a different one. 

- Undo Button: Allows you to undo last made change.

- Undo to Initial Button: Allows you to revert back to origing computation that the solver produced. 

- Ranked Warnings: Red, Yellow, and Blue, bordered blocks that say what rank each warning is. 


## Future Work

- Rework the amount of sections teaching to amount of credits teaching (as each section has the same value in terms of credits to the solver)

- Add more constraints/professor accomodations

- Use of previous semesters

## Google OR Tools Info

Google OR Tools is an open source suite that focuses on finding the best solution for a problem out of many possible solutions. We use the constraint programming library (CP-SAT) for our code that has its own solver with its own algorithms and a model where we customize it for our problem.

Constraint programming focuses on programming restrictions and rules to the model where the solver then takes the model and finds the solution to it. The algorithms of how it finds the solution are done by the library and don't matter to us. What we care about is how we program the constraints to best represent our course-assignment program.

You can find the installation for OR-Tools Python here:
https://developers.google.com/optimization/install

<u>Common Constraint/Model Functions used in code</u>:

Add() - Function that implements a rule to the model by finding a solution where the input boolean expression is true.

AddAtMostOne() - Function that takes in a list of boolean literals where at most one of these literals can be true.

maximize() - Objective function where the solver tries to find the solution with the greatest value for the input


<u>Documentation</u>:

https://developers.google.com/optimization/reference/python/sat/python/cp_model#cp_model.CpSolver (Simpler to read documentation)

https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html (Contains all the functions)

https://github.com/google/or-tools/tree/main/ortools/sat/docs (Contains helpful descriptions on how to use the functions)

https://developers.google.com/optimization/scheduling/employee_scheduling (A helpful example similar to our program)

## Deployment Info

The website is deployed to the site https://profpair.onrender.com using Render's free deployment option.  The computational power for the free version is highly limited, so if more CPU is required, the plan will need to be upgraded to a paid version.  All of the files required for deploying using render can be found in the render_development folder of the repository.  Any time a commit is made to the "stable" branch, the deployed site will automatically update (may take some time, but usually quite fast).

## Git Management System

Our git workflow consists of 5 main branches:

- Stable: Finalized code that produces a working output. 

- Approved: Code that has been approved by a second member of the team (one who didn't work on it), but hasn't been approved by the client yet.

- Development: Where all of the code first goes to be tested and worked on.

- Documentation: Branch for all commenting and document work in the code repository.

- Enhancement: Branch for testing and reviewing specific sections of code. 
