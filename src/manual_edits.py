from flask import request, jsonify
import pandas as pd

# Global state for the manual-edit system
_current_df = None                # The dataframe currently displayed/edited
_edit_history = []                # Stack of previous states for undo
_initial_state = None             # First computed solver schedule
_available_profs = []             # List of professors for dropdowns
_sections_meta = None             # Time + campus metadata for conflicts
_max_sections_by_prof = {}        # Professor → max sections allowed
_prof_possible_courses = {}       # Professor → allowed/preferred courses


def init_manual_edits(df: pd.DataFrame, professor_names, sections_meta_df=None, prefs_df=None):
    """
    Initialize editing environment.
    Loads:
      • df (computed schedule)
      • professor_names (for dropdowns)
      • prefs_df (teaching preferences file)
      • sections_meta_df (times + campus conflict info)
    """
    global _current_df, _edit_history, _initial_state
    global _available_profs, _sections_meta, _max_sections_by_prof, _prof_possible_courses

    _current_df = df.copy()
    _initial_state = df.copy()
    _edit_history = []

    # Clean professor dropdown names
    _available_profs = sorted({str(n).strip() for n in professor_names if str(n).strip()})

    _max_sections_by_prof = {}
    _prof_possible_courses = {}

    # Load professor max sections + course preferences
    if prefs_df is not None and not prefs_df.empty:
        for _, row in prefs_df.iterrows():
            name = str(row.get("name") or "").strip()
            if not name:
                continue

            # Load max_sections
            try:
                _max_sections_by_prof[name] = int(row.get("max_sections", 0))
            except:
                _max_sections_by_prof[name] = 0

            # Load possible courses
            raw = str(row.get("possible_courses") or "").strip()
            if raw:
                clean = [c.strip() for c in raw.split(",") if c.strip()]
            else:
                clean = []
            _prof_possible_courses[name] = clean

    # Load section metadata (used for time + location conflicts)
    if sections_meta_df is not None and not sections_meta_df.empty:
        meta = sections_meta_df.copy()
        meta["key"] = meta["Course and Section"].astype(str).str.strip().str.lower()
        meta["Campus"] = meta["Campus"].astype(str).str.strip()
        meta["Time"] = meta["Time"].astype(str).str.strip()
        _sections_meta = meta
    else:
        _sections_meta = None


def render_editable_table(df: pd.DataFrame) -> str:
    """
    Convert current dataframe into editable HTML
    with dropdown menus for changing assignments.
    """
    cols = list(df.columns)

    # Ensure Section + Assigned Professor appear first
    preferred = [c for c in ["Section", "Assigned Professor"] if c in cols]
    rest = [c for c in cols if c not in preferred]
    header = preferred + rest

    # Build header row
    html = "<table class='table table-bordered table-striped'><thead><tr>"
    for c in header:
        html += f"<th>{c}</th>"
    html += "<th>Action</th></tr></thead><tbody>"

    # Build rows for each section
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


def manual_edit():
    """
    Apply a manual edit (remove, adjunct, replace) and recheck warnings.
    """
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

    # Save previous version for undo
    _edit_history.append(_current_df.copy())

    # Find the row being edited
    mask = _current_df["Section"].astype(str).str.strip().str.lower() == section.lower()
    if not mask.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    old_prof = _current_df.loc[mask, "Assigned Professor"].iloc[0]

    # Apply the chosen action
    if action == "remove":
        _current_df.loc[mask, "Assigned Professor"] = "UNASSIGNED"
        msg = f"Removed professor from '{section}' (was '{old_prof}')."

    elif action == "adjunct":
        _current_df.loc[mask, "Assigned Professor"] = "ADJUNCT"
        msg = f"Replaced professor with ADJUNCT for '{section}'."

    else:  # replace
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


def undo():
    """
    Undo the most recent edit.
    """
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


def undo_to_initial():
    """
    Reset schedule back to the original solver-generated state.
    """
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


def _bit_segments(bitstring: str):
    """
    Split schedule bitstring into separate (day_mask, hour_mask) chunks.
    """
    if not isinstance(bitstring, str):
        return []
    bitstring = bitstring.strip()
    if bitstring == "-" or len(bitstring) < 18:
        return []

    segs = []
    for start in range(0, len(bitstring), 18):
        seg = bitstring[start:start + 18]
        if len(seg) < 18:
            continue
        try:
            day_mask = int(seg[:5], 2)
            hour_mask = int(seg[5:18], 2)
            segs.append((day_mask, hour_mask))
        except ValueError:
            continue
    return segs


def _segments_overlap(segs1, segs2):
    """
    True if two schedules overlap in day AND hour.
    """
    for d1, h1 in segs1:
        for d2, h2 in segs2:
            if (d1 & d2) and (h1 & h2):
                return True
    return False


def _check_constraints(df: pd.DataFrame):
    """
    Evaluate all warnings:
      • duplicate assignments
      • unassigned classes
      • overload (medium)
      • underload (low)
      • preference mismatch (low)
      • time conflict (high)
      • location conflict (high)
    """
    warns = []
    seen = set()

    if df is None or df.empty:
        return _rank_warnings([])

    # Duplicate assignments
    dupes = df[df.duplicated(subset=["Assigned Professor", "Section"], keep=False)]
    for _, r in dupes.iterrows():
        key = (r["Assigned Professor"], r["Section"])
        if key not in seen:
            warns.append(("low", f"Duplicate: {r['Assigned Professor']} teaching {r['Section']} twice."))
            seen.add(key)

    # Unassigned classes
    unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]
    ignore = '99|685|692|695|696|693|690|490'
    unassigned = unassigned[~unassigned["Section"].str.contains(ignore, regex=True, na=False)]

    for _, r in unassigned.iterrows():
        key = ("unassigned", r["Section"])
        if key not in seen:
            warns.append(("low", f"No professor assigned for {r['Section']}."))
            seen.add(key)

    # Overload
    if _max_sections_by_prof:
        counts = df["Assigned Professor"].value_counts()
        for prof, count in counts.items():
            if prof in ["", "UNASSIGNED", "ADJUNCT"]:
                continue
            limit = _max_sections_by_prof.get(prof, 0)
            if count > limit:
                warns.append(("medium", f"Overload: {prof} assigned {count} sections (max {limit})."))

    # Underload
    for prof, limit in _max_sections_by_prof.items():
        if prof in ["", "UNASSIGNED", "ADJUNCT"]:
            continue
        assigned = int((df["Assigned Professor"] == prof).sum())
        if assigned < limit:
            warns.append(("low", f"{prof} underloaded: assigned {assigned} of {limit}."))

    # Preference mismatch
    if "Course_Num" in df.columns:
        for _, row in df.iterrows():
            prof = row["Assigned Professor"]
            if prof in ["", "UNASSIGNED", "ADJUNCT"]:
                continue
            course = str(row.get("Course_Num") or "").strip()
            prefs = _prof_possible_courses.get(prof, [])
            if prefs and course not in prefs:
                warns.append(("low", f"{prof} assigned {row['Section']} — not in their listed preferences."))

    # Time + location conflicts
    if _sections_meta is not None and not _sections_meta.empty:
        assigned_profs = df["Assigned Professor"].unique()
        for prof in assigned_profs:
            if prof in ["", "UNASSIGNED", "ADJUNCT"]:
                continue

            sec_keys = df[df["Assigned Professor"] == prof]["Section"].astype(str).str.strip().str.lower()
            meta = _sections_meta[_sections_meta["key"].isin(sec_keys)]
            rows = meta.drop_duplicates("key").to_dict("records")

            for i in range(len(rows)):
                for j in range(i + 1, len(rows)):
                    r1, r2 = rows[i], rows[j]
                    s1 = r1["Course and Section"]
                    s2 = r2["Course and Section"]
                    c1 = r1.get("Campus", "")
                    c2 = r2.get("Campus", "")
                    t1 = _bit_segments(r1.get("Time", ""))
                    t2 = _bit_segments(r2.get("Time", ""))

                    if not t1 or not t2:
                        continue

                    if _segments_overlap(t1, t2):
                        warns.append(("high", f"Time conflict: {prof} has overlapping classes ({s1} & {s2})."))
                        if c1 and c2 and c1 != c2:
                            warns.append(("high",
                                          f"Location conflict: {prof} has {s1} ({c1}) and {s2} ({c2}) overlapping."))

    return _rank_warnings(warns)


def _rank_warnings(warns):
    """
    Format warnings into three severity groups using Bootstrap alerts.
    """
    ranked = {"high": [], "medium": [], "low": []}

    for level, text in warns:
        ranked[level].append(text)

    out = []

    if ranked["high"]:
        out.append(
            "<div class='alert alert-danger border-4 border-danger shadow-sm p-3 mb-4'>"
            "<h4 class='fw-bold text-danger-emphasis'>Critical Conflicts — Must Fix Immediately</h4><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li><strong>{w}</strong></li>" for w in ranked["high"]) +
            "</ul></div>"
        )

    if ranked["medium"]:
        out.append(
            "<div class='alert alert-warning border-3 border-warning-subtle shadow-sm p-3 mb-3'>"
            "<h5 class='fw-bold text-warning-emphasis'>Medium Priority — Workload / Overload</h5><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li>{w}</li>" for w in ranked["medium"]) +
            "</ul></div>"
        )

    if ranked["low"]:
        out.append(
            "<div class='alert alert-info border-2 border-info-subtle shadow-sm p-3'>"
            "<h6 class='fw-bold text-info-emphasis'>Low Priority — Minor or Informational</h6><hr>"
            "<ul class='mb-0'>" +
            "".join(f"<li>{w}</li>" for w in ranked["low"]) +
            "</ul></div>"
        )

    return out


def get_current_df():
    """Return the currently edited dataframe (used when exporting)."""
    global _current_df
    return _current_df

