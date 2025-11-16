from flask import request, jsonify
import pandas as pd

_current_df = None
_edit_history = []
_initial_state = None
_available_profs = []
_sections_meta = None
_max_sections_by_prof = {}



def init_manual_edits(df: pd.DataFrame, professor_names, sections_meta_df=None, prefs_df=None):
    """Initialize editing environment, reset undo stacks, and store an initial clean baseline."""
    global _current_df, _edit_history, _initial_state, _available_profs, _sections_meta, _max_sections_by_prof

    _current_df = df.copy()
    _edit_history = []
    _initial_state = df.copy()

    _available_profs = sorted({str(n).strip() for n in professor_names if str(n).strip()})
    _max_sections_by_prof = {}
    
    # Initialization & Configuration
    if prefs_df is not None and "max_sections" in prefs_df.columns:
        for _, row in prefs_df.iterrows():
            name = str(row.get("name") or row.get("Name") or row.get("Professor") or "").strip()
            if name:
                try:
                    _max_sections_by_prof[name] = int(row["max_sections"])
                except Exception:
                    continue

    if sections_meta_df is not None and not sections_meta_df.empty:
        meta = sections_meta_df.copy()
        meta["key"] = meta["Course and Section"].astype(str).str.strip().str.lower()
        meta["Campus"] = meta["Campus"].astype(str).str.strip()
        meta["Time"] = meta["Time"].astype(str).str.strip()
        _sections_meta = meta
    else:
        _sections_meta = None

# Converting the DataFrame into an HTML table
def render_editable_table(df: pd.DataFrame) -> str:
    """Render table with per-row dropdowns for edits."""
    cols = list(df.columns)
    preferred = [c for c in ["Section", "Assigned Professor"] if c in cols]
    rest = [c for c in cols if c not in preferred]
    header = preferred + rest

    html = "<table class='table table-bordered table-striped'><thead><tr>"
    html += "".join(f"<th>{c}</th>" for c in header)
    html += "<th>Action</th></tr></thead><tbody>"

    for i, row in df.iterrows():
        section = row.get("Section", "")
        cells = "".join(f"<td>{row.get(c, '')}</td>" for c in header)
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

"""
This function keeps track of manual edits'
history for the undo option and performs the actions
when the user selects an action to be applied.
"""
def manual_edit():
    """Apply edit and push the previous state for undo."""
    global _current_df, _edit_history
    if _current_df is None:
        return jsonify({"error": "No schedule loaded."}), 400

    data = request.get_json(force=True, silent=True) or {}
    section = (data.get("section") or "").strip()
    action = (data.get("actionType") or "").strip()
    new_prof = (data.get("new_professor") or "").strip()

    if not section:
        return jsonify({"error": "Section is required."}), 400
    if action not in {"remove", "adjunct", "replace"}:
        return jsonify({"error": "Invalid action."}), 400

    _edit_history.append(_current_df.copy())

    mask = _current_df["Section"].astype(str).str.strip().str.lower() == section.lower()
    if not mask.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    old_prof = _current_df.loc[mask, "Assigned Professor"].iloc[0]

    if action == "remove":
        _current_df.loc[mask, "Assigned Professor"] = "UNASSIGNED"
        msg = f"Removed professor from '{section}' (was '{old_prof}')."
    elif action == "adjunct":
        _current_df.loc[mask, "Assigned Professor"] = "ADJUNCT"
        msg = f"Replaced professor with ADJUNCT for '{section}'."
    else:
        if not new_prof:
            return jsonify({"error": "Please select a professor to replace with."}), 400
        _current_df.loc[mask, "Assigned Professor"] = new_prof
        msg = f"Replaced professor for '{section}' with '{new_prof}'."

    warnings = _check_constraints(_current_df)
    return jsonify({
        "message": msg,
        "warnings": warnings,
        "table_html": render_editable_table(_current_df)
    })

"""
This function implements the undo action.  This
is only for the stepping undo, so it moves back
to the last manual edit made.
"""
def undo():
    """Undo one edit at a time — supports multiple sequential undos."""
    global _current_df, _edit_history
    if not _edit_history:
        return jsonify({
            "message": "No more edits to undo.",
            "warnings": _check_constraints(_current_df),
            "table_html": render_editable_table(_current_df)
        })

    _current_df = _edit_history.pop()
    warnings = _check_constraints(_current_df)
    return jsonify({
        "message": "Undo successful.",
        "warnings": warnings,
        "table_html": render_editable_table(_current_df)
    })

"""
This function is the big undo which goes back
to the last clean spot.
"""
def undo_to_initial():
    """Undo all edits and revert to the very first uploaded clean slate."""
    global _current_df, _initial_state, _edit_history
    if _initial_state is None:
        return jsonify({
            "message": "No initial slate found.",
            "warnings": _check_constraints(_current_df),
            "table_html": render_editable_table(_current_df)
        })

    _current_df = _initial_state.copy()
    _edit_history.clear()
    return jsonify({
        "message": "Reverted to initial slate (upload baseline).",
        "warnings": [],
        "table_html": render_editable_table(_current_df)
    })

"""
This function is for processing the date/time
bit string.  This funciton specifically splits
the bit string to separate the date and time pieces.
"""
def _bit_segments(bitstring: str):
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
            day_mask = int(seg[:5], 2)
            hour_mask = int(seg[5:18], 2)
            segs.append((day_mask, hour_mask))
        except ValueError:
            continue
    return segs

"""
This function is called repeatedly and is
to compare dates and times to see if they
overlap or not.
"""
def _segments_overlap(segs1, segs2):
    for d1, h1 in segs1:
        for d2, h2 in segs2:
            if (d1 & d2) and (h1 & h2):
                return True
    return False

"""
This function is to be called after each manual
edit is applied.  This function checks the constraints
to see if any were violated.  This function keeps a log
of all of the warnings to be printed later along with
their ranking of severity to the schedule.
"""
def _check_constraints(df: pd.DataFrame):
    warns = []
    seen = set()
    if df is None or df.empty:
        return _rank_warnings([])

    dupes = df[df.duplicated(subset=["Assigned Professor", "Section"], keep=False)]
    for _, r in dupes.iterrows():
        key = (r["Assigned Professor"], r["Section"])
        if key not in seen:
            warns.append(("low", f"Duplicate: {r['Assigned Professor']} teaching {r['Section']} twice."))
            seen.add(key)

    unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]

    # Gets rid of sections that we shouldn't concern about having a professor assigned to it
    sections_not_needed_for_assignment = '99|685|692|695|696|693|690|490'
    is_section_not_needed = unassigned["Section"].str.contains(sections_not_needed_for_assignment, regex=True,na=False)

    unassigned = unassigned[~is_section_not_needed]
    for _, r in unassigned.iterrows():
        key = ("unassigned", r["Section"])
        if key not in seen:
            warns.append(("low", f"No professor assigned for {r['Section']}."))
            seen.add(key)

    if _max_sections_by_prof:
        counts = df["Assigned Professor"].value_counts()
        for prof, count in counts.items():
            if prof in ["", "UNASSIGNED", "ADJUNCT"]:
                continue
            limit = _max_sections_by_prof.get(prof)
            if limit and count > limit:
                warns.append(("medium", f"Overload: {prof} assigned {count} sections (max {limit})."))

    if _sections_meta is not None and not _sections_meta.empty:
        for prof in df["Assigned Professor"].unique():
            if prof in ["", "UNASSIGNED", "ADJUNCT"]:
                continue
            sec_keys = [str(s).strip().lower() for s in df[df["Assigned Professor"] == prof]["Section"].tolist()]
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
                        warns.append(("high", f"Time conflict: {prof} has overlapping classes ({s1} & {s2})."))
                        if campus1 and campus2 and campus1 != campus2:
                            warns.append(("high", f"Location conflict: {prof} has {s1} ({campus1}) and {s2} ({campus2}) overlapping."))

    return _rank_warnings(warns)

"""
This function separates the log of all of the
warnings based on their severity.  This function
is to be called before printing the warnings, so
warnings can be shown separately based on level
of importance.
"""
def _rank_warnings(warns):
    """Group warnings into ranked categories with strong visual separation."""
    ranked = {"high": [], "medium": [], "low": []}
    for level, text in warns:
        ranked[level].append(text)

    output = []

    if ranked["high"]:
        output.append(
            "<div class='alert alert-danger border-4 border-danger shadow-sm p-3 mb-4'>"
            "<h4 class='fw-bold text-danger-emphasis'> Critical Conflicts — Must Fix Immediately</h4><hr>"
            "<ul class='mb-0'>" + "".join(f"<li><strong>{w}</strong></li>" for w in ranked["high"]) + "</ul></div>"
        )

    if ranked["medium"]:
        output.append(
            "<div class='alert alert-warning border-3 border-warning-subtle shadow-sm p-3 mb-3'>"
            "<h5 class='fw-bold text-warning-emphasis'> Medium Priority — Workload / Overload</h5><hr>"
            "<ul class='mb-0'>" + "".join(f"<li>{w}</li>" for w in ranked["medium"]) + "</ul></div>"
        )

    if ranked["low"]:
        output.append(
            "<div class='alert alert-info border-2 border-info-subtle shadow-sm p-3'>"
            "<h6 class='fw-bold text-info-emphasis'> Low Priority — Minor or Informational</h6><hr>"
            "<ul class='mb-0'>" + "".join(f"<li>{w}</li>" for w in ranked["low"]) + "</ul></div>"
        )

    return output

# Getter function for the current dataframe displayed to the frontend
def get_current_df():
    global _current_df
    return _current_df