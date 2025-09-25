:- dynamic(assign/2).

% Professors
professor(Adams).
professor(Bobeldyk).
professor(Rafiq).
professor(Carrier).
professor(Woodring).

% Sections
section(CIS_162).
section(CIS_163).
section(CIS_263).
section(CIS_343).
section(CIS_353).


% Section Time
section_time(CIS_162,Monday_9am).
section_time(CIS_162,Monday_10am).
section_time(CIS_162,Wednesday_9am).
section_time(CIS_162,Wednesday_10am).
section_time(CIS_162,Friday_9am).
section_time(CIS_162,Friday_10am).

section_time(CIS_163,Monday_9am).
section_time(CIS_163,Monday_10am).
section_time(CIS_163,Wednesday_9am).
section_time(CIS_163,Wednesday_10am).
section_time(CIS_163,Friday_9am).
section_time(CIS_163,Friday_10am).

section_time(CIS_263,Tuesday_8am).
section_time(CIS_263,Tuesday_9am).
section_time(CIS_263,Tuesday_10am).
section_time(CIS_263,Thursday_8am).
section_time(CIS_263,Thursday_9am).
section_time(CIS_263,Thursday_10am).

section_time(CIS_263,Monday_8am).
section_time(CIS_263,Monday_9am).
section_time(CIS_263,Monday_10am).
section_time(CIS_263,Wednesday_8am).
section_time(CIS_263,Wednesday_9am).
section_time(CIS_263,Wednesday_10am).

section_time(CIS_163,Monday_11am).
section_time(CIS_163,Monday_12pm).
section_time(CIS_163,Wednesday_11am).
section_time(CIS_163,Wednesday_12pm).
section_time(CIS_163,Friday_11am).
section_time(CIS_163,Friday_12pm).


% Rules/Functions
available(Professor, New_Section) :-
    professor(Professor),
    section(New_Section).

assign(Professor, Section) :-
    available(Professor,Section),
    assertz(assign(Professor, Section)).


