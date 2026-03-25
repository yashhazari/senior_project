from flask import Flask, render_template_string, request, send_file, url_for, jsonify
import os
import pandas as pd
import tempfile
import traceback
from datetime import datetime

# modules
import backend_solver
import data_process
import helper_calculations
from manual_edits import init_manual_edits, render_editable_table, manual_edit, undo, undo_to_initial, get_current_df

app = Flask(__name__)

UPLOAD_FOLDER = tempfile.mkdtemp()

# Output Files
RESULT_FILE = os.path.join(UPLOAD_FOLDER, "result_output.xlsx")
RESULT_CSV_FILE = os.path.join(UPLOAD_FOLDER, "result_output.csv")

"""
This file is the main file for our frontend and calls 
on functions and classes created in other files to perform
the operations required for both manually editing the schedule
and for having the Google OR Tools constraint solver
create an automatic schedule based on the rules/constraints
outlined in other files.
"""

# ---------------- HTML TEMPLATE ----------------
# Creates the UI
# Includes file uploads, buttons, tables
# Includes stats and path maps for buttons
# Includes display for warnings and buttons for manual edits
TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Course Assignment Solver</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <!-- Bootstrap CSS (no JS bundle needed for this page) -->
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <style>
    body { background: #f6f8fb; }
    .card-kpi .title { font-size:.85rem; color:#6c757d; }
    .card-kpi .value { font-weight:700; font-size:1.25rem; }
    .scroll-wrap { max-height: 70vh; overflow:auto; }
    table thead th { position: sticky; top: 0; background: #fff; z-index: 1; }
    .step { display:flex; align-items:center; gap:.5rem; }
    .step span.circle {
      width: 26px; height: 26px; border-radius: 50%;
      display:inline-flex; align-items:center; justify-content:center;
      background:#0d6efd; color:#fff; font-weight:700; font-size:.9rem;
    }
    .dz {
      border:2px dashed #dee2e6; border-radius:.75rem; padding:1rem;
      background:#fff;
    }
    .file-pill { display:inline-block; padding:.25rem .5rem; border-radius:999px;
      background:#e9ecef; font-size:.85rem; }
    #busy {
      position:fixed; inset:0; background:rgba(255,255,255,.6);
      display:none; align-items:center; justify-content:center; z-index:2000;
    }
    #busy.show { display:flex; }
    .edit-badge { font-size:.75rem; }
  </style>
</head>
<body>
  <div class="container py-4 py-md-5">

    <h2 class="mb-4 text-center">Course Assignment Solver</h2>

    <!-- Steps -->
    <div class="row g-3 mb-3">
      <div class="col-md-4">
        <div class="step">
          <span class="circle">1</span>
          <div>
            <div class="fw-semibold">Upload sections.csv</div>
            <div class="text-body-tertiary">Your class sections & meeting info</div>
          </div>
        </div>
      </div>
      <div class="col-md-4">
        <div class="step">
          <span class="circle">2</span>
          <div>
            <div class="fw-semibold">Upload teaching_prefs.csv</div>
            <div class="text-body-tertiary">Professor preferences / capacities</div>
          </div>
        </div>
      </div>
      <div class="col-md-4">
        <div class="step">
          <span class="circle">3</span>
          <div>
            <div class="fw-semibold">Compute & Review</div>
            <div class="text-body-tertiary">Get matches, export, manual edits</div>
          </div>
        </div>
      </div>
    </div>

    <!-- Upload / Compute -->
    <form id="computeForm" action="{{ url_for('compute') }}" method="post" enctype="multipart/form-data"
          class="border p-3 p-md-4 rounded bg-white shadow-sm">

      <div class="row g-3">
        <div class="col-md-6">
          <label for="sections_file" class="form-label">Sections CSV</label>
          <div class="dz">
            <input class="form-control" type="file" id="sections_file" name="sections_file" accept=".csv">
            <div class="mt-2" id="sectionsSelected" aria-live="polite"></div>
          </div>
        </div>
        <div class="col-md-6">
          <label for="prefs_file" class="form-label">Teaching Prefs CSV</label>
          <div class="dz">
            <input class="form-control" type="file" id="prefs_file" name="prefs_file" accept=".csv">
            <div class="mt-2" id="prefsSelected" aria-live="polite"></div>
          </div>
        </div>
      </div>

      <div class="d-flex flex-column flex-md-row gap-2 mt-3">
        <button id="computeBtn" class="btn btn-primary flex-fill" type="submit" disabled>Compute</button>
        <a class="btn btn-outline-secondary" href="{{ url_for('download') }}">Download CSV</a>
        <button class="btn btn-outline-warning" type="button" onclick="undoLast()">Undo last edit</button>
        <button class="btn btn-outline-danger" type="button" onclick="undoToInitial()">Undo to initial</button>
      </div>

      <div id="responseArea" class="mt-3" aria-live="polite"></div>

      <!-- KPIs -->
      <div id="kpis" class="row g-3 mt-3 d-none">
        <div class="col-6 col-md-3">
          <div class="card card-kpi"><div class="card-body">
            <div class="title">Sections</div><div id="m_sections" class="value">—</div>
          </div></div>
        </div>
        <div class="col-6 col-md-3">
          <div class="card card-kpi"><div class="card-body">
            <div class="title">Assigned</div><div id="m_assigned" class="value">—</div>
          </div></div>
        </div>
      </div>
          

      <!-- Results -->
      <div class="scroll-wrap mt-3">
        <div id="tableWrap"></div>
      </div>
    </form>

    <!-- Busy overlay -->
    <div id="busy" role="status" aria-label="Computing">
      <div class="spinner-border" role="status" aria-hidden="true"></div>
    </div>

  </div>

  <script>
  // ----------- Step-control: enable Compute only when both files present -----------
  const sectionsInput = document.getElementById('sections_file');
  const prefsInput    = document.getElementById('prefs_file');
  const computeBtn    = document.getElementById('computeBtn');
  const responseArea  = document.getElementById('responseArea');
  const kpiRow        = document.getElementById('kpis');

  function updateComputeState(){
    computeBtn.disabled = !(sectionsInput.files.length && prefsInput.files.length);
  }
  sectionsInput.addEventListener('change', () => {
    const n = sectionsInput.files[0]?.name ?? '';
    document.getElementById('sectionsSelected').innerHTML = n ? `<span class="file-pill">Selected: ${n}</span>` : '';
    updateComputeState();
  });
  prefsInput.addEventListener('change', () => {
    const n = prefsInput.files[0]?.name ?? '';
    document.getElementById('prefsSelected').innerHTML = n ? `<span class="file-pill">Selected: ${n}</span>` : '';
    updateComputeState();
  });

  // ----------- Lightweight header peek -----------
  async function peekHeaders(file){
    return new Promise((resolve) => {
      const r = new FileReader();
      r.onload = () => {
        const first = (r.result.split(/\\r?\\n/)[0] || '');
        resolve(first.split(',').map(h => h.trim()));
      };
      r.readAsText(file.slice(0, 4096));
    });
  }

  async function clientValidate(files){
    // Adjust these to your true required headers (kept generic and forgiving)
    const reqSections = ["Course and Section","Crn","Inst Type","Crd Hrs","Camp Code",
                       "Days/Times","Building/Room","Start/End","Session","Sched type",
                       "Seats Available","Limit","Enrolled","Wait Cap","Wait Cnt","Instructor(s)","Notes"];
    const reqPrefs    = ["name","max_sections","possible_courses"];

    const [hs, hp] = await Promise.all([peekHeaders(files.sections), peekHeaders(files.prefs)]);
    const missS = reqSections.filter(h => !hs.includes(h));
    const missP = reqPrefs.filter(h => !hp.includes(h));

    if (missS.length || missP.length){
      const msg = [
        missS.length ? `Sections seems to be missing: <strong>${missS.join(", ")}</strong>` : "",
        missP.length ? `Prefs seems to be missing: <strong>${missP.join(", ")}</strong>` : ""
      ].filter(Boolean).join("<br>");
      responseArea.innerHTML = `<div class="alert alert-warning">${msg}<div class="small text-muted mt-1">You can still try Compute; the server will validate precisely.</div></div>`;
    } else {
      responseArea.innerHTML = "";
    }
  }

  // ----------- Submit with overlay + friendly errors -----------
  document.getElementById('computeForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const sections = sectionsInput.files[0];
    const prefs    = prefsInput.files[0];
    if (!sections || !prefs) return;

    // Best-effort preflight
    clientValidate({sections, prefs}).catch(()=>{});

    const busy = document.getElementById('busy');
    busy.classList.add('show');

    try {
      const fd = new FormData();
      fd.append('sections_file', sections);
      fd.append('prefs_file', prefs);

      const res = await fetch(e.currentTarget.action, { method: "POST", body: fd });
      const data = await res.json();

      if (!res.ok || data.error){
        const msg = data?.error || "We couldn’t process those files. Please confirm the headers and try again.";
        responseArea.innerHTML = `<div class="alert alert-danger">${msg}</div>`;
        return;
      }

      // Table HTML
      document.getElementById("tableWrap").innerHTML = data.table_html || "";
      updateAssignedCountFromTable();

      // KPIs
      if (data.metrics){
        kpiRow.classList.remove('d-none');
        document.getElementById('m_sections').textContent = data.metrics.sections ?? "—";
        document.getElementById('m_assigned').textContent = data.metrics.assigned ?? "—";
      }

      // Message + warnings
      const warns = (data.warnings && data.warnings.length) ? `<div class="mt-2">${data.warnings.join("")}</div>` : "";
      responseArea.innerHTML = `<div class="alert alert-success">${data.message || "Computed."}</div>${warns}`;
    } catch (err){
      responseArea.innerHTML = `<div class="alert alert-danger">Network error. Please try again.</div>`;
    } finally {
      busy.classList.remove('show');
    }
  });

  // ----------- Copy table to CSV -----------
  function tableToCSV(){
    const rows = [...document.querySelectorAll('#tableWrap table tr')];
    if (!rows.length) return "";
    return rows.map(tr => {
      const cells = [...tr.children].map(td => `"${(td.innerText||'').replaceAll('"','""')}"`);
      return cells.join(',');
    }).join('\\n');
  }

  async function downloadCSV(){
    const text = tableToCSV();
    if (!text){
      responseArea.innerHTML = `<div class="alert alert-info">No table to download.</div>`;
      return;
    }
    
    const blob = new Blob([text], { type: "text/csv" });
    const url = window.URL.createObjectURL(blob);
    
    const a = document.createElement("a");
    a.href = url;
    a.download = "results.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    
    window.URL.revokeObjectURL(url);
    
    responseArea.innerHTML = `<div class="alert alert-info">CSV download started.</div>`;
  }
  window.downloadCSV = downloadCSV;


  // ----------- Undo to initial (confirm) -----------
  async function undoToInitial(){
    if (!confirm("Revert all edits back to the initial schedule?\nThis cannot be undone.")) return;
    const res = await fetch("{{ url_for('undo_to_initial') }}", { method:"POST" });
    const data = await res.json();
    if (data.error){
      responseArea.innerHTML = `<div class="alert alert-danger">${data.error}</div>`;
      return;
    }
    document.getElementById("tableWrap").innerHTML = data.table_html || "";
    updateAssignedCountFromTable();
    responseArea.innerHTML = `<div class="alert alert-success">Reverted to initial.</div>`;
  }
  window.undoToInitial = undoToInitial;

  // ----------- Row flash helper for manual_edit success -----------
  function flashRow(rowId){
    const r = document.getElementById(rowId);
    if(!r) return;
    r.classList.add('table-success');
    setTimeout(()=> r.classList.remove('table-success'), 900);
  }
  window.flashRow = flashRow;
  function toggleProfessorDropdown(actionId, profId){
    const action = document.getElementById(actionId)?.value || "";
    const profSel = document.getElementById(profId);
    if (!profSel) return;
    profSel.style.display = (action === "replace") ? "" : "none";
  }
  function updateAssignedCountFromTable() {
  const wrap = document.getElementById("tableWrap");
  const table = wrap ? wrap.querySelector("table") : null;
  if (!table) return;

  // Find the column index of "Assigned Professor"
  const ths = [...table.querySelectorAll("thead th")];
  const assignedIdx = ths.findIndex(
    th => th.textContent.trim().toLowerCase() === "assigned professor"
  );
  if (assignedIdx < 0) return;

  const rows = [...table.querySelectorAll("tbody tr")];
  let assigned = 0;
  for (const tr of rows) {
    const td = tr.children[assignedIdx];
    const val = (td?.textContent || "").trim();
    if (val && val.toUpperCase() !== "UNASSIGNED") assigned += 1;
  }

  const mAssigned = document.getElementById("m_assigned");
  if (mAssigned) mAssigned.textContent = assigned;

  // (Optional) keep sections count in sync too
  const mSections = document.getElementById("m_sections");
  if (mSections) mSections.textContent = rows.length;
  }  
  
  // Apply a manual edit via /manual_edit and refresh the table + warnings
  async function applyEdit(section, actionType, profId){
    const responseArea = document.getElementById('responseArea');
    const profSel = document.getElementById(profId);
    const new_professor = (actionType === "replace" && profSel) ? (profSel.value || "") : "";

    if (!actionType){
      responseArea.innerHTML = `<div class="alert alert-danger">Please choose an action.</div>`;
      return;
    }
    if (actionType === "replace" && !new_professor){
      responseArea.innerHTML = `<div class="alert alert-danger">Please select a professor.</div>`;
      return;
    }

    try {
      const res = await fetch("{{ url_for('manual_edit') }}", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ section, actionType, new_professor })
      });
      const data = await res.json();

      if (!res.ok || data.error){
        responseArea.innerHTML = `<div class='alert alert-danger'>${data?.error || "Edit failed."}</div>`;
        return;
      }

      // Re-render table + warnings/message
      document.getElementById("tableWrap").innerHTML = data.table_html || "";
      updateAssignedCountFromTable();
      const warns = (data.warnings && data.warnings.length) ? data.warnings.join("") : "";
      responseArea.innerHTML = `<div class='alert alert-success'>${data.message || "Change applied."}</div>${warns}`;
    } catch {
      responseArea.innerHTML = `<div class="alert alert-danger">Network error applying edit.</div>`;
    }
  }

  // Undo last edit (calls /undo)
  async function undoLast(){
    const responseArea = document.getElementById('responseArea');
    try {
      const res = await fetch("{{ url_for('undo') }}", { method: "POST" });
      const data = await res.json();

      if (!res.ok || data.error){
        responseArea.innerHTML = `<div class='alert alert-danger'>${data?.error || "Undo failed."}</div>`;
        return;
      }

      if (data.table_html) {
        document.getElementById("tableWrap").innerHTML = data.table_html;
      }
      const warns = (data.warnings && data.warnings.length) ? data.warnings.join("") : "";
      responseArea.innerHTML = `<div class='alert alert-info'>${data.message || "Undo successful."}</div>${warns}`;
    } catch {
      responseArea.innerHTML = `<div class="alert alert-danger">Network error during undo.</div>`;
    }
  }
  </script>
</body>
</html>
"""

# ---------------- HELPERS ----------------
# Function for helping debug
def _friendly_fail(msg="We couldn’t process those files. Please confirm the headers and try again."):
    return jsonify({"error": msg})

# Function for computing courses that are UNASSIGNED
def _compute_metrics(df: pd.DataFrame) -> dict:
    # Safe defaults if columns not present
    try:
        sections = len(df)
        assigned = int((df.get("Assigned Professor").fillna("") != "UNASSIGNED").sum()) if "Assigned Professor" in df.columns else None
        adjunct  = int((df.get("Assigned Professor").fillna("").str.contains("ADJUNCT", case=False)).sum()) if "Assigned Professor" in df.columns else None
        # No dedicated violation columns right now; leave as 0
        # Available for implementation if needed
        viol     = 0
        return {"sections": sections, "assigned": assigned, "adjunct": adjunct, "violations": viol}
    except Exception:
        return {}

# ---------------- ROUTES ----------------
"""
This route is to create the template for when
the website is opened.  This will be the white background
with the upload files options and the compute button.
"""
@app.route("/")
def index():
    return render_template_string(TEMPLATE)

"""
This function is routed to be called when the
compute button is pressed.  The code uses the uploaded
files to be passed in for the constraint solver to work.
"""
@app.route("/compute", methods=["POST"])
def compute():
    """Handle uploaded files, run solver, and initialize editing."""
    try:
        if "sections_file" not in request.files or "prefs_file" not in request.files:
            return _friendly_fail("Please upload both files."), 400

        sections_file = request.files["sections_file"]
        prefs_file    = request.files["prefs_file"]
        if not sections_file or not prefs_file:
            return _friendly_fail("Please upload both files."), 400

        # --- Save uploads to temp paths (the solver API wants file paths) ---
        tmp_sections = os.path.join(UPLOAD_FOLDER, "uploaded_sections.csv")
        tmp_prefs    = os.path.join(UPLOAD_FOLDER, "uploaded_prefs.csv")
        sections_file.save(tmp_sections)
        # --- Normalize Days/Times so original sections.csv and downloaded CSV both work ---
        try:
            df = pd.read_csv(tmp_sections)

            if "Days/Times" in df.columns:
                # Remove both Windows (\r\n) and Unix (\n) newlines and flatten them into spaces
                df["Days/Times"] = df["Days/Times"].str.replace("\r\n", " ", regex=False)
                df["Days/Times"] = df["Days/Times"].str.replace("\n", " ", regex=False)

                # Write the cleaned version back so downstream code sees a consistent format
                df.to_csv(tmp_sections, index=False)
        except Exception as e:
            app.logger.exception("Failed to normalize Days/Times in uploaded sections: %s", e)
        prefs_file.save(tmp_prefs)

        # --- Run  solver (writes Excel to RESULT_FILE and returns its path) ---
        try:
            out_path, frontend_output_df = backend_solver.backend_solver_compute(
                sections_path=tmp_sections,
                prefs_path=tmp_prefs,
                output_path=RESULT_FILE
            )
        except ImportError:
            app.logger.exception("Backend import failed")
            return jsonify({"error": "The optimization solver isn't available in this environment. Ensure 'ortools' is installed."}), 500

        # --- Load the solver's results (must contain 'Section' & 'Assigned Professor') ---
        result_df = frontend_output_df

        # --- Build metadata for constraint checks / warnings (Campus, Time, key) ---
        sections_meta_df, meta_removed_df = data_process.process_csv_sections(tmp_sections)
        prefs_df         = data_process.process_csv_professors_manual_edits(tmp_prefs)  # normalized: name, max_sections, possible_courses

        # --- Initialize manual edits (provides dropdown options & warnings hooks) ---
        prof_names = prefs_df["name"].dropna().astype(str).str.strip().unique().tolist()
        init_manual_edits(
            result_df,
            professor_names=sorted([p for p in prof_names if p]),
            sections_meta_df=sections_meta_df,
            prefs_df=prefs_df
        )

        # --- Render editable table and summary metrics ---
        table_html = render_editable_table(result_df)
        metrics    = _compute_metrics(result_df)

        return jsonify({
            "message": "Matching complete.",
            "table_html": table_html,
            "warnings": [],
            "metrics": metrics,
        })
    except Exception as e:
        app.logger.exception("Compute failed")
        # Show a more actionable one-liner to the user
        # Useful for debugging
        return jsonify({"error": f"Processing failed: {type(e).__name__}: {e}"}), 400

"""
This function is called when the download button
is pressed.  This is only possible after running
the computation.
"""
@app.route("/download")
def download():
    try:
      full_result_df = pd.read_excel(RESULT_FILE)

      # Create timestamped filename
      timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
      global RESULT_CSV_FILE
      RESULT_CSV_FILE = os.path.join(UPLOAD_FOLDER, f"result_output_{timestamp}.csv")

      full_result_df.to_csv(RESULT_CSV_FILE, index=False)
      
      current_df = get_current_df()
      data_process.merge_edited_changes(current_df, RESULT_CSV_FILE)

    except Exception as e:
      app.logger.exception("Failed to create CSV from Excel: %s", e)

    if os.path.exists(RESULT_CSV_FILE):
        return send_file(RESULT_CSV_FILE, as_attachment=True)
    return "No result file available", 404


# ---------------- ROUTE REGISTRATION ----------------
app.add_url_rule("/manual_edit", view_func=manual_edit, methods=["POST"])
app.add_url_rule("/undo", view_func=undo, methods=["POST"])
app.add_url_rule("/undo_to_initial", view_func=undo_to_initial, methods=["POST"])

# ---------------- MAIN ----------------
if __name__ == '__main__':
    app.run(debug=True)

