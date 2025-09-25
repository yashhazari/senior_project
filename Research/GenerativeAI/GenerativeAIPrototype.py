import pandas as pd
import random
import re
df = pd.read_excel("sections.xlsx")
df = df[~df['Course and Section'].str.contains("LAB", na=False)]
df = df[df['Seats Available'] != "Cancelled"]
df = df[['Instructor(s)', 'Course and Section', 'Days/Times', 'Building/Room']]

def extract_course_num(x):
    try:
        return int(str(x).split()[0])
    except:
        return 9999

df = df[df['Course and Section'].apply(extract_course_num) < 685]

df = df[df['Days/Times'].notna() & df['Building/Room'].notna()]
df = df[df['Days/Times'].str.strip() != ""]
df = df[df['Building/Room'].str.strip() != ""]
df['Mode'] = df['Building/Room'].apply(lambda x: "Online" if "ONLINE" in str(x).upper() else "In-Person")

def clean_text(val):
    if pd.isna(val):
        return ""
    return str(val).replace("_x000D_", "").strip()

df = df.apply(lambda col: col.map(clean_text))
professors = {}
for _, row in df.iterrows():
    prof = row['Instructor(s)']
    if prof:
        professors.setdefault(prof, []).append({
            "course": row['Course and Section'],
            "days": row['Days/Times'],
            "location": row['Building/Room'],
            "mode": row['Mode']
        })

def detect_pattern(days_str):
    days_str = days_str.upper().replace(" ", "")
    if re.match(r'^MWF', days_str):
        return "MWF"
    elif re.match(r'^TR', days_str):
        return "TR"
    return None

def parse_time(days_str):
    days_str = days_str.upper().replace("_X000D_", "").replace(" ", "")
    match = re.search(r'(\d{3,4})-(\d{3,4})', days_str)
    if match:
        start = int(match.group(1))
        end = int(match.group(2))
        return start, end
    return None, None

def overlaps(c1, c2):
    if detect_pattern(c1['days']) != detect_pattern(c2['days']):
        return False
    start1, end1 = parse_time(c1['days'])
    start2, end2 = parse_time(c2['days'])
    if start1 is None or start2 is None:
        return False
    return not (end1 <= start2 or end2 <= start1)

all_valid_profs = []
for prof, courses in professors.items():
    if any(detect_pattern(c['days']) for c in courses):
        all_valid_profs.append(prof)

selected_profs = random.sample(all_valid_profs, k=min(3, len(all_valid_profs)))
assigned_courses = set()
schedule = {}

for prof in selected_profs:
    courses = professors[prof]
    random.shuffle(courses)
    schedule[prof] = []
    for c in courses:
        if c['course'] in assigned_courses:
            continue
        if any(overlaps(c, existing) for existing in schedule[prof]):
            continue
        schedule[prof].append(c)
        assigned_courses.add(c['course'])
        if len(schedule[prof]) == 3:
            break

for prof, classes in schedule.items():
    print(f"\nInstructor: {prof}")
    for c in classes:
        print(f"  - Course: {c['course']}")
        print(f"    Days/Times: {c['days']}")
        print(f"    Location: {c['location']}")
        print(f"    Mode: {c['mode']}")

