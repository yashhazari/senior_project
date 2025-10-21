from flask import request, jsonify
import pandas as pd

_current_df = None
_edit_history = []
_available_profs = []

def init_manual_edits(df: pd.DataFrame, professor_names):
    """
    Initialize / refresh the in-memory edit context.
    - df: the schedule result dataframe (must have columns ["Section", "Assigned Professor"])
    - professor_names: iterable of professor names to populate the 'Replace' dropdown.
    """
    global _current_df, _edit_history, _available_profs
    _current_df = df.copy()
    _edit_history = []
    _available_profs = sorted({str(n).strip() for n in professor_names if str(n).strip()})

def render_editable_table(df: pd.DataFrame) -> str:
    """
    Render the schedule table with per-row:
      - Action dropdown (remove/adjunct/replace)
      - Professor dropdown (hidden unless 'replace' chosen)
      - Apply button
    """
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

        controls = f"""
        <td>
          <div class="d-flex flex-column gap-1">
            <select id="{action_id}" class="form-select form-select-sm" onchange="toggleProfessorDropdown('{action_id}', '{prof_id}')">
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
        """

        html += f"<tr>{cells}{controls}</tr>"

    html += "</tbody></table>"
    return html

def manual_edit():
    """Flask view: POST {section, actionType, new_professor?} -> updates DF and returns new table + warnings."""
    global _current_df, _edit_history
    if _current_df is None:
        return jsonify({"error": "No schedule is loaded yet."}), 400

    data = request.get_json(force=True, silent=True) or {}
    section = (data.get("section") or "").strip()
    action = (data.get("actionType") or "").strip()
    new_prof = (data.get("new_professor") or "").strip()

    if not section:
        return jsonify({"error": "Section is required."}), 400
    if action not in {"remove", "adjunct", "replace"}:
        return jsonify({"error": "Invalid action."}), 400

    mask = (_current_df["Section"] == section)
    if not mask.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    _edit_history.append(_current_df.copy())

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
    table_html = render_editable_table(_current_df)
    return jsonify({"message": msg, "warnings": warnings, "table_html": table_html})

def undo():
    """Flask view: POST -> undo last edit."""
    global _current_df, _edit_history
    if not _edit_history:
        return jsonify({"message": "No edits to undo.", "table_html": render_editable_table(_current_df) if _current_df is not None else ""})
    _current_df = _edit_history.pop()
    return jsonify({"message": "Last edit undone successfully.", "table_html": render_editable_table(_current_df)})

def _check_constraints(df: pd.DataFrame):
    warns = []
    if "Assigned Professor" in df.columns and "Section" in df.columns:
        dupes = df[df.duplicated(subset=["Assigned Professor", "Section"], keep=False)]
        for _, r in dupes.iterrows():
            warns.append(f"⚠️ Duplicate: {r['Assigned Professor']} teaching {r['Section']} twice.")
        unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]
        for _, r in unassigned.iterrows():
            warns.append(f"⚠️ No professor assigned for {r['Section']}.")
    return warns

