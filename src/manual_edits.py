from flask import request, jsonify
import pandas as pd

_current_df = None
_edit_history = []
_available_profs = []
_sections_meta = None


def init_manual_edits(df: pd.DataFrame, professor_names, sections_meta_df=None):
    """
    Initialize the edit system.
    - df: result table with columns ["Section", "Assigned Professor"]
    - professor_names: list/iterable of professor names for the Replace dropdown
    - sections_meta_df: processed sections (from process_csv_sections) with bitstring "Time"
    """
    global _current_df, _edit_history, _available_profs, _sections_meta
    _current_df = df.copy()
    _edit_history = []
    _available_profs = sorted({str(n).strip() for n in professor_names if str(n).strip()})
    if sections_meta_df is not None and not sections_meta_df.empty:
        meta = sections_meta_df.copy()
        # Normalize a lowercase key for joins
        meta["key"] = meta["Course and Section"].astype(str).str.strip().str.lower()
        meta["Campus"] = meta["Campus"].astype(str).str.strip()
        meta["Time"] = meta["Time"].astype(str).str.strip()
        _sections_meta = meta
    else:
        _sections_meta = None


def render_editable_table(df: pd.DataFrame) -> str:
    """
    Render the schedule table with per-row "Remove/Adjunct/Replace" and Apply Change button.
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

        html += f"""
        <tr>{cells}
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
        </tr>
        """

    html += "</tbody></table>"
    return html


def manual_edit():
    """
    POST JSON: {section, actionType, new_professor?}
    Updates the in-memory DF, recomputes warnings, returns HTML + warnings.
    """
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
    """Undo most recent edit."""
    global _current_df, _edit_history
    if not _edit_history:
        return jsonify({
            "message": "No edits to undo.",
            "table_html": render_editable_table(_current_df) if _current_df is not None else ""
        })
    _current_df = _edit_history.pop()
    return jsonify({
        "message": "Last edit undone successfully.",
        "table_html": render_editable_table(_current_df)
    })


def _bit_segments(bitstring: str):
    """
    Split a bitstring into 18-bit segments (5 day bits + 13 hour bits).
    Returns list of tuples: [(day_mask_int, hour_mask_int), ...]
    """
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
        days_bits = seg[:5]
        hours_bits = seg[5:18]
        try:
            day_mask = int(days_bits, 2)
            hour_mask = int(hours_bits, 2)
        except ValueError:
            continue
        segs.append((day_mask, hour_mask))
    return segs


def _segments_overlap(segs1, segs2):
    """
    True if any segment pair overlaps: (days intersect) AND (hours intersect).
    """
    for d1, h1 in segs1:
        for d2, h2 in segs2:
            if (d1 & d2) != 0 and (h1 & h2) != 0:
                return True
    return False


def _check_constraints(df: pd.DataFrame):
    """
    Checks:
      - Duplicate section assigned to same professor twice
      - Unassigned sections
      - Time conflicts (bitstring overlap on same days & hours)
      - Location conflicts (different campuses + overlapping time)
    Uses _sections_meta for "Time" (bitstring) & "Campus".
    """
    warns = []
    seen = set()

    if "Assigned Professor" not in df.columns or "Section" not in df.columns:
        return warns

    dupes = df[df.duplicated(subset=["Assigned Professor", "Section"], keep=False)]
    for _, r in dupes.iterrows():
        key = (r["Assigned Professor"].strip().lower(), "duplicate", r["Section"].strip().lower())
        if key not in seen:
            warns.append(f"⚠️ Duplicate: {r['Assigned Professor']} teaching {r['Section']} twice.")
            seen.add(key)

    unassigned = df[df["Assigned Professor"].isin(["", "UNASSIGNED", None])]
    for _, r in unassigned.iterrows():
        key = ("unassigned", r["Section"].strip().lower())
        if key not in seen:
            warns.append(f"⚠️ No professor assigned for {r['Section']}.")
            seen.add(key)

    if _sections_meta is None or _sections_meta.empty:
        return warns

    for prof in df["Assigned Professor"].unique():
        if prof in ["", "UNASSIGNED", "ADJUNCT"]:
            continue

        sec_keys = [str(s).strip().lower() for s in df[df["Assigned Professor"] == prof]["Section"].tolist()]
        meta = _sections_meta[_sections_meta["key"].isin(sec_keys)].drop_duplicates(subset=["key"])
        rows = meta.to_dict("records")

        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                r1, r2 = rows[i], rows[j]
                s1 = r1["Course and Section"]
                s2 = r2["Course and Section"]
                campus1 = r1.get("Campus", "")
                campus2 = r2.get("Campus", "")
                t1 = r1.get("Time", "")
                t2 = r2.get("Time", "")

                segs1 = _bit_segments(t1)
                segs2 = _bit_segments(t2)
                if not segs1 or not segs2:
                    continue

                if _segments_overlap(segs1, segs2):
                    pair = tuple(sorted([s1, s2]))
                    # Time conflict (same campus OR no campus info)
                    key_time = (prof.strip().lower(), "time", *pair)
                    if key_time not in seen:
                        warns.append(f"⚠️ Time conflict: {prof} has overlapping classes ({pair[0]} & {pair[1]}).")
                        seen.add(key_time)

                    # Location conflict (different campuses)
                    if campus1 and campus2 and campus1 != campus2:
                        key_loc = (prof.strip().lower(), "location", *pair)
                        if key_loc not in seen:
                            warns.append(
                                f"⚠️ Location conflict: {prof} has {pair[0]} ({campus1}) and {pair[1]} ({campus2}) overlapping in time."
                            )
                            seen.add(key_loc)

    return warns

