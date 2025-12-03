from flask import request, jsonify
import pandas as pd
import re

_current_df = None
_edit_history = []
_initial_state = None

_available_profs = []
_sections_meta = None
_max_sections_by_prof = {}
_prof_possible_courses = {}

# ---------------- INIT ----------------

def init_manual_edits(df, professor_names, sections_meta_df=None, prefs_df=None):
    """
    Initializes:
      - current dataframe for editing
      - professor list
      - max_sections
      - preference lists
      - metadata (Campus, Time, key)
    """
    global _current_df, _edit_history, _initial_state
    global _available_profs, _sections_meta, _max_sections_by_prof, _prof_possible_courses

    _current_df = df.copy()
    _initial_state = df.copy()
    _edit_history = []

    _available_profs = sorted({str(p).strip() for p in professor_names if str(p).strip()})

    # max_sections + preferences
    _max_sections_by_prof = {}
    _prof_possible_courses = {}

    if prefs_df is not None and not prefs_df.empty:

        for _, row in prefs_df.iterrows():
            name = str(row.get("name", "")).strip()
            if not name:
                continue

            # max sections
            try:
                _max_sections_by_prof[name] = int(row.get("max_sections", 0))
            except:
                _max_sections_by_prof[name] = 0

            # preferences (normalize: CIS353 → cis353)
            raw = str(row.get("possible_courses", ""))
            prefs = []
            for course in raw.split(","):
                cleaned = course.upper().replace(" ", "").strip()
                if cleaned.startswith("CIS") and len(cleaned) >= 6:
                    prefs.append(cleaned.lower())    # cis353

            _prof_possible_courses[name] = prefs

    # section metadata
    if sections_meta_df is not None and not sections_meta_df.empty:
        meta = sections_meta_df.copy()
        meta["key"] = meta["Course and Section"].astype(str).str.strip().str.lower()
        meta["Campus"] = meta["Campus"].astype(str).str.strip()
        meta["Time"] = meta["Time"].astype(str).str.strip()
        _sections_meta = meta
    else:
        _sections_meta = None


# ---------------- TABLE RENDER ----------------

def render_editable_table(df):
    cols = list(df.columns)
    preferred = [c for c in ["Section", "Assigned Professor"] if c in cols]
    rest = [c for c in cols if c not in preferred]
    headers = preferred + rest

    html = "<table class='table table-bordered table-striped'><thead><tr>"
    html += "".join(f"<th>{c}</th>" for c in headers)
    html += "<th>Action</th></tr></thead><tbody>"

    for i, row in df.iterrows():
        section = row["Section"]
        cells = "".join(f"<td>{row.get(c, '')}</td>" for c in headers)

        action_id = f"action_{i}"
        prof_id = f"prof_{i}"
        prof_opts = "".join(f"<option value='{p}'>{p}</option>" for p in _available_profs)

        html += f"""
        <tr>{cells}
          <td>
            <div class="d-flex flex-column gap-1">

              <select id="{action_id}" class="form-select form-select-sm"
                onchange="toggleProfessorDropdown('{action_id}', '{prof_id}')">
                <option value="">-- Choose Action --</option>
                <option value="remove">Remove Professor</option>
                <option value="adjunct">Replace with ADJUNCT</option>
                <option value="replace">Replace Professor</option>
              </select>

              <select id="{prof_id}" class="form-select form-select-sm" style="display:none;">
                <option value="">-- Select Professor --</option>
                {prof_opts}
              </select>

              <button type="button" class="btn btn-sm btn-warning"
                onclick="applyEdit('{section}', document.getElementById('{action_id}').value, '{prof_id}')">
                Apply Change
              </button>

            </div>
          </td>
        </tr>
        """

    html += "</tbody></table>"
    return html


# ---------------- EDIT ACTION ----------------

def manual_edit():
    global _current_df, _edit_history

    data = request.get_json(force=True, silent=True) or {}
    section = (data.get("section") or "").strip()
    action = (data.get("actionType") or "").strip()
    new_prof = (data.get("new_professor") or "").strip()

    if not section:
        return jsonify({"error": "Section is required."}), 400

    if action not in {"remove", "adjunct", "replace"}:
        return jsonify({"error": "Invalid action."}), 400

    # Save undo state
    _edit_history.append(_current_df.copy())

    mask = _current_df["Section"].str.strip().str.lower() == section.lower()
    if not mask.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    old_prof = _current_df.loc[mask, "Assigned Professor"].iloc[0]

    # perform edit
    if action == "remove":
        _current_df.loc[mask, "Assigned Professor"] = "UNASSIGNED"
        msg = f"Removed professor from {section}."

    elif action == "adjunct":
        _current_df.loc[mask, "Assigned Professor"] = "ADJUNCT"
        msg = f"Replaced professor with ADJUNCT for {section}."

    else:  # replace
        if not new_prof:
            return jsonify({"error": "Select a professor."}), 400

        _current_df.loc[mask, "Assigned Professor"] = new_prof
        msg = f"Replaced {old_prof} with {new_prof} for {section}."

    warnings = _check_constraints(_current_df)

    return jsonify({
        "message": msg,
        "warnings": warnings,
        "table_html": render_editable_table(_current_df)
    })


def undo():
    global _current_df, _edit_history

    if not _edit_history:
        return jsonify({
            "message": "No more edits.",
            "warnings": _check_constraints(_current_df),
            "table_html": render_editable_table(_current_df)
        })

    _current_df = _edit_history.pop()

    return jsonify({
        "message": "Undo successful.",
        "warnings": _check_constraints(_current_df),
        "table_html": render_editable_table(_current_df)
    })


def undo_to_initial():
    global _current_df, _initial_state, _edit_history

    _current_df = _initial_state.copy()
    _edit_history.clear()

    return jsonify({
        "message": "Reverted to initial.",
        "warnings": [],
        "table_html": render_editable_table(_current_df)
    })


# ---------------- HELPERS ----------------

def _extract_section_course_prefix(section_str):
    """
    Example:
      '353 - 01' -> 'cis353'
    """
    if not isinstance(section_str, str):
        return ""
    m = re.match(r"(\d{3})", section_str.strip())
    return ("cis" + m.group(1)).lower() if m else ""


def _bit_segments(bitstring):
    if not isinstance(bitstring, str):
        return []
    bitstring = bitstring.strip()
    if bitstring == "-" or len(bitstring) < 18:
        return []

    segs = []
    for start in range(0, len(bitstring), 18):
        seg = bitstring[start:start+18]
        if len(seg) < 18:
            continue
        try:
            segs.append((int(seg[:5], 2), int(seg[5:], 2)))
        except:
            continue
    return segs


def _segments_overlap(segs1, segs2):
    for d1, h1 in segs1:
        for d2, h2 in segs2:
            if (d1 & d2) and (h1 & h2):
                return True
    return False

def _segments_back_to_back(segs1, segs2):
    for seg1_day, seg1_time in segs1:
        for seg2_day, seg2_time in segs2:
            if seg1_day & seg2_day:
                seg1_hours_surrounding_class = ((seg1_time << 1) | (seg1_time >> 1) | seg1_time) ^ seg1_time

                if seg1_hours_surrounding_class & seg2_time:
                  return True
                
    return False

# ---------------- CONSTRAINT CHECKING ----------------

def _check_constraints(df):
    warnings = []
    seen = set()

    # 1. Unassigned sections (LOW)
    unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]
    ignore = r"99|685|692|695|696|693|690|490"
    unassigned = unassigned[~unassigned["Section"].str.contains(ignore, regex=True, na=False)]

    for _, r in unassigned.iterrows():
        warnings.append(("low", f"No professor assigned for {r['Section']}."))

    # 2. Overload (MEDIUM)
    if _max_sections_by_prof:
        counts = df["Assigned Professor"].value_counts()
        for prof, count in counts.items():
            if prof in _max_sections_by_prof:
                max_allowed = _max_sections_by_prof[prof]
                if count > max_allowed:
                    warnings.append(("medium", f"Overload: {prof} assigned {count} (max {max_allowed})."))

    # 3. Underload (LOW)
    for prof, max_allowed in _max_sections_by_prof.items():
        assigned = int((df["Assigned Professor"] == prof).sum())
        if assigned < max_allowed:
            warnings.append(("low", f"{prof} underloaded: {assigned} of {max_allowed}."))

    # 4. Preference mismatch (LOW)
    for _, r in df.iterrows():
        prof = r["Assigned Professor"]
        if prof in ["UNASSIGNED", "ADJUNCT", ""]:
            continue
        if prof not in _prof_possible_courses:
            continue

        section_prefix = _extract_section_course_prefix(r["Section"])
        prefs = _prof_possible_courses.get(prof, [])

        if prefs and section_prefix not in prefs:
            warnings.append(("low", f"{prof} assigned {r['Section']} — not in their listed preferences."))

    # 5. Time + location conflicts (HIGH)
    if _sections_meta is not None and not _sections_meta.empty:
        for prof in df["Assigned Professor"].unique():
            if prof in ["UNASSIGNED", "ADJUNCT", ""]:
                continue

            sec_keys = [str(s).lower() for s in df[df["Assigned Professor"] == prof]["Section"]]
            meta = _sections_meta[_sections_meta["key"].isin(sec_keys)].drop_duplicates("key")
            rows = meta.to_dict("records")

            for i in range(len(rows)):
                for j in range(i+1, len(rows)):
                    r1, r2 = rows[i], rows[j]
                    s1, s2 = r1["Course and Section"], r2["Course and Section"]
                    campus1, campus2 = r1.get("Campus", ""), r2.get("Campus", "")
                    segs1, segs2 = _bit_segments(r1.get("Time", "")), _bit_segments(r2.get("Time", ""))

                    if not segs1 or not segs2:
                        continue

                    if _segments_overlap(segs1, segs2):
                        warnings.append(("high", f"Time conflict: {prof} has classes {s1} and {s2} overlapping."))

                    else:  
                        if campus1 and campus2:
                            if campus1 != campus2 and campus1 != "No Location" and campus2 != "No Location":
                                if _segments_back_to_back(segs1, segs2):
                                        warnings.append(("high",
                                            f"Location conflict: {prof} has {s1} ({campus1}) and {s2} ({campus2}) back to back."
                                        ))

    # 6. Teaching too many preps check (LOW)
    all_assigned_professors = df["Assigned Professor"].unique().tolist()
    prof_prep_dict = {str(professor):set() for professor in all_assigned_professors}
    for _, row in df.iterrows():
        row_professor = row["Assigned Professor"]
        if row_professor != "UNASSIGNED" and row_professor != "ADJUNCT":
            prof_prep_dict[row_professor].add(str(row["Section"])[:3])
    
    for professor_key in prof_prep_dict:
        if len(prof_prep_dict[professor_key]) >= 3:
            warnings.append(("low", f"Too many preps conflict: {professor_key} is teaching 3 or more preps ({prof_prep_dict[professor_key]}) ."))

    return _rank_warnings(warnings)


# ---------------- RANKED WARNING OUTPUT ----------------

def _rank_warnings(warns):
    ranked = {"high": [], "medium": [], "low": []}
    for lvl, text in warns:
        ranked[lvl].append(text)

    out = []

    if ranked["high"]:
        out.append(
            "<div class='alert alert-danger border-4 border-danger shadow-sm p-3 mb-4'>"
            "<h4 class='fw-bold text-danger-emphasis'> Critical Conflicts — Must Fix Immediately</h4><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li><strong>{w}</strong></li>" for w in ranked["high"]) +
            "</ul></div>"
        )

    if ranked["medium"]:
        out.append(
            "<div class='alert alert-warning border-3 border-warning-subtle shadow-sm p-3 mb-3'>"
            "<h5 class='fw-bold text-warning-emphasis'> Medium Priority — Workload / Overload</h5><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li>{w}</li>" for w in ranked["medium"]) +
            "</ul></div>"
        )

    if ranked["low"]:
        out.append(
            "<div class='alert alert-info border-2 border-info-subtle shadow-sm p-3'>"
            "<h6 class='fw-bold text-info-emphasis'> Low Priority — Minor or Informational</h6><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li>{w}</li>" for w in ranked["low"]) +
            "</ul></div>"
        )

    return out


def get_current_df():
    return _current_df

