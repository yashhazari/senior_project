from flask import request, jsonify
import pandas as pd
import re

_current_df = None
_edit_history = []
_initial_state = None
_available_profs = []
_sections_meta = None
_max_sections_by_prof = {}
_prof_possible_courses = {}   # normalized, like "cis353"


def init_manual_edits(df, professor_names, sections_meta_df=None, prefs_df=None):
    """
    Loads:
    - current_df for editing
    - professor dropdown list
    - max_sections
    - possible_courses (normalized to 'cis353')
    """
    global _current_df, _initial_state, _edit_history
    global _available_profs, _sections_meta, _max_sections_by_prof, _prof_possible_courses

    _current_df = df.copy()
    _initial_state = df.copy()
    _edit_history = []

    _available_profs = sorted({str(p).strip() for p in professor_names if str(p).strip()})

    _max_sections_by_prof = {}
    _prof_possible_courses = {}


    # LOAD TEACHING PREFS CORRECTLY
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

            # normalize preferences
            raw = str(row.get("possible_courses", ""))
            prefs = []

            for course in raw.split(","):
                cleaned = (
                    course.upper()
                          .replace(" ", "")   # CIS 353 → CIS353
                          .replace("\xa0", "")
                          .strip()
                )
                if cleaned.startswith("CIS") and len(cleaned) >= 6:
                    prefs.append(cleaned.lower())   # cis353

            _prof_possible_courses[name] = prefs

    # SECTION METADATA
    if sections_meta_df is not None and not sections_meta_df.empty:
        meta = sections_meta_df.copy()
        meta["key"] = meta["Course and Section"].str.strip().str.lower()
        meta["Campus"] = meta["Campus"].astype(str).str.strip()
        meta["Time"] = meta["Time"].astype(str).str.strip()
        _sections_meta = meta
    else:
        _sections_meta = None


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

    _edit_history.append(_current_df.copy())

    mask = _current_df["Section"].str.strip().str.lower() == section.lower()
    if not mask.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    old_prof = _current_df.loc[mask, "Assigned Professor"].iloc[0]

    if action == "remove":
        _current_df.loc[mask, "Assigned Professor"] = "UNASSIGNED"
        msg = f"Removed professor from {section}."

    elif action == "adjunct":
        _current_df.loc[mask, "Assigned Professor"] = "ADJUNCT"
        msg = f"Replaced professor with ADJUNCT for {section}."

    else:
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


# THE FIX: correct course extraction
def _extract_section_course_prefix(section_str):
    """
    Converts:
        "353 - 01" → "cis353"
        "101 - 02" → "cis101"
    """
    if not isinstance(section_str, str):
        return ""

    m = re.match(r"(\d{3})", section_str.strip())
    if not m:
        return ""

    return ("cis" + m.group(1)).lower()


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


def _check_constraints(df):
    warnings = []

    # unassigned
    unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]
    ignore = r"99|685|692|695|696|693|690|490"
    unassigned = unassigned[~unassigned["Section"].str.contains(ignore, regex=True, na=False)]
    for _, r in unassigned.iterrows():
        warnings.append(("low", f"No professor assigned for {r['Section']}."))

    # overload
    counts = df["Assigned Professor"].value_counts()
    for prof, count in counts.items():
        if prof not in _max_sections_by_prof:
            continue
        max_allowed = _max_sections_by_prof[prof]
        if count > max_allowed:
            warnings.append(("medium", f"Overload: {prof} assigned {count} (max {max_allowed})."))

    # underload
    for prof, max_allowed in _max_sections_by_prof.items():
        assigned = int((df["Assigned Professor"] == prof).sum())
        if assigned < max_allowed:
            warnings.append(("low", f"{prof} underloaded: {assigned} of {max_allowed}."))

    # PREFERENCE MISMATCH
    for _, row in df.iterrows():
        prof = row["Assigned Professor"]
        if prof not in _prof_possible_courses:
            continue
        if prof in ["UNASSIGNED", "ADJUNCT", ""]:
            continue

        section_prefix = _extract_section_course_prefix(row["Section"])   # cis353
        prefs = _prof_possible_courses.get(prof, [])

        if prefs and section_prefix not in prefs:
            warnings.append(("low",
                f"{prof} assigned {row['Section']} — not in their listed preferences."
            ))

    return _rank_warnings(warnings)


def _rank_warnings(warns):
    ranked = {"high": [], "medium": [], "low": []}
    for lvl, msg in warns:
        ranked[lvl].append(msg)

    out = []
    if ranked["high"]:
        out.append("<div class='alert alert-danger'><ul>" +
                   "".join(f"<li>{x}</li>" for x in ranked["high"]) +
                   "</ul></div>")
    if ranked["medium"]:
        out.append("<div class='alert alert-warning'><ul>" +
                   "".join(f"<li>{x}</li>" for x in ranked["medium"]) +
                   "</ul></div>")
    if ranked["low"]:
        out.append("<div class='alert alert-info'><ul>" +
                   "".join(f"<li>{x}</li>" for x in ranked["low"]) +
                   "</ul></div>")
    return out


def get_current_df():
    return _current_df
