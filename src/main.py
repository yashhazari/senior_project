from flask import Flask, render_template_string, request, send_file, url_for
import os
import pandas as pd
import tempfile
import traceback
import backend_solver
import data_process
import helper_calculations
from manual_edits import init_manual_edits, render_editable_table, manual_edit, undo, undo_to_initial

app = Flask(__name__)

UPLOAD_FOLDER = tempfile.mkdtemp()
RESULT_FILE = os.path.join(UPLOAD_FOLDER, "result_output.xlsx")
"""
This file is the main file for our frontend and calls 
on functions and classes created in other files to perform
the operations required for both manually editing the schedule
and for having the Google OR Tools constraint solver
create an automatic schedule based on the rules/constraints
outlined in other files.
"""
# ---------------- HTML TEMPLATE ----------------
# HTML Code to create User Interface
# Includes file uploads, buttons, scrollable table
# Includes dropdown and buttons for manual edits
# Includes path mapping for buttons
# Includes display for the warnings from manual edits
TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Course Assignment Solver</title>
  <link
    rel="stylesheet"
    href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css"
  />
  <style>
    .scroll-wrap { max-height: 700px; overflow-y: auto; }
  </style>
</head>
<body class="bg-light">
  <div class="container py-5">
    <h2 class="mb-4 text-center">Course Assignment Solver</h2>

    <!-- Upload Form -->
    <form
      action="{{ url_for('compute') }}"
      method="post"
      enctype="multipart/form-data"
      class="border p-4 rounded bg-white shadow-sm"
    >
      <div class="mb-3">
        <label for="sections_file" class="form-label fw-bold">Upload Sections File</label>
        <input class="form-control" type="file" name="sections_file" accept=".csv,.xlsx" required />
      </div>

      <div class="mb-3">
        <label for="prefs_file" class="form-label fw-bold">Upload Teaching Preferences File</label>
        <input class="form-control" type="file" name="prefs_file" accept=".csv,.xlsx" required />
      </div>

      <button type="submit" class="btn btn-primary w-100">Compute</button>
    </form>

    {% if error %}
      <div class="alert alert-danger mt-4">{{ error }}</div>
    {% endif %}

    {% if tables %}
    <div class="mt-5">
      <h4>✅ Computation Complete!</h4>
      {% for table in tables %}
        <div id="tableWrap" class="table-responsive scroll-wrap">{{ table|safe }}</div>
      {% endfor %}
    </div>

    <div class="mt-3 d-flex flex-wrap gap-2">
      <a href="{{ download_link }}" class="btn btn-success">Download Result File</a>
      <button type="button" class="btn btn-secondary" onclick="undoEdit()">Undo Last Edit</button>
      <button type="button" class="btn btn-danger" onclick="undoToInitial()">Undo to Initial Slate</button>
    </div>

    <div id="responseArea" class="mt-3"></div>
    {% endif %}
  </div>

  {% if tables %}
  <script>
    function toggleProfessorDropdown(actionSelectId, profSelectId) {
      const action = document.getElementById(actionSelectId).value;
      const profDD = document.getElementById(profSelectId);
      if (profDD) profDD.style.display = (action === "replace") ? "block" : "none";
    }

    async function applyEdit(section, actionType, profSelectId) {
      const responseArea = document.getElementById("responseArea");
      if (!actionType) {
        responseArea.innerHTML = '<div class="alert alert-danger">Please choose an action.</div>';
        return;
      }

      let new_professor = "";
      if (actionType === "replace") {
        const dd = document.getElementById(profSelectId);
        if (!dd || !dd.value) {
          responseArea.innerHTML = '<div class="alert alert-danger">Please select a professor before applying.</div>';
          return;
        }
        new_professor = dd.value;
      }

      const res = await fetch("/manual_edit", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ section, actionType, new_professor })
      });

      const data = await res.json();
      if (data.error) {
        responseArea.innerHTML = `<div class='alert alert-danger'>${data.error}</div>`;
        return;
      }

      document.getElementById("tableWrap").innerHTML = data.table_html;
      let warnHTML = "";
      if (data.warnings && data.warnings.length > 0) {
        warnHTML = data.warnings.join("");
      }
      responseArea.innerHTML =
        `<div class='alert alert-success'>${data.message}</div>${warnHTML}`;
    }

    async function undoEdit() {
      const res = await fetch("/undo", { method: "POST" });
      const data = await res.json();
      if (data.table_html) {
        document.getElementById("tableWrap").innerHTML = data.table_html;
      }
      let warnHTML = "";
      if (data.warnings && data.warnings.length > 0) {
        warnHTML = data.warnings.join("");
      }
      document.getElementById("responseArea").innerHTML =
        `<div class='alert alert-info'>${data.message}</div>${warnHTML}`;
    }

    async function undoToInitial() {
      const res = await fetch("/undo_to_initial", { method: "POST" });
      const data = await res.json();
      if (data.table_html) {
        document.getElementById("tableWrap").innerHTML = data.table_html;
      }
      let warnHTML = "";
      if (data.warnings && data.warnings.length > 0) {
        warnHTML = data.warnings.join("");
      }
      document.getElementById("responseArea").innerHTML =
        `<div class='alert alert-info'>${data.message}</div>${warnHTML}`;
    }
  </script>
  {% endif %}
</body>
</html>
"""


# ---------------- ROUTES ----------------
"""
This route is to create the template for when
the website is opened.  This will be the white background
with the upload files options and the compute button.
"""
@app.route('/')
def index():
    return render_template_string(TEMPLATE)

"""
This function is routed to be called when the
compute button is pressed.  The code uses the uploaded
files to be passed in for the constraint solver to work.
"""
@app.route('/compute', methods=['POST'])
@app.route('/compute/', methods=['POST'])
def compute():
    """Handle uploaded files, run solver, and initialize editing."""
    try:
        sections_file = request.files.get('sections_file')
        prefs_file = request.files.get('prefs_file')
        if not sections_file or not prefs_file:
            return render_template_string(TEMPLATE, error="Please upload both files.")

        sections_path = os.path.join(UPLOAD_FOLDER, sections_file.filename)
        prefs_path = os.path.join(UPLOAD_FOLDER, prefs_file.filename)
        sections_file.save(sections_path)
        prefs_file.save(prefs_path)

        # Compute schedule -- Calling the backend_solver function
        result_path = backend_solver.backend_solver_compute(
            sections_path=sections_path,
            prefs_path=prefs_path,
            output_path=RESULT_FILE
        )
        if not os.path.exists(result_path):
            raise FileNotFoundError("Expected result file not found after computation.")

        # Load results -- Puts results into the downloadable file
        # Puts the results into the scrollable display table
        df = pd.read_csv(result_path) if result_path.endswith(".csv") else pd.read_excel(result_path)
        prof_df = pd.read_csv(prefs_path) if prefs_path.endswith(".csv") else pd.read_excel(prefs_path)

        prof_col = next((c for c in prof_df.columns if c.lower() in
                        ["name", "professor name", "instructor", "instructor(s)"]), None)
        available_profs = prof_df[prof_col].dropna().map(str).unique().tolist() if prof_col else []

        sections_meta_df = data_process.process_csv_sections(sections_path)

        # Initialize manual edit state
        # Starts allowing manual edits using the interface
        # in the table
        init_manual_edits(df, available_profs, sections_meta_df, prefs_df=prof_df)

        table_html = render_editable_table(df)
        return render_template_string(
            TEMPLATE,
            tables=[table_html],
            download_link='/download'
        )

    except Exception as e:
        print("❌ Error during computation:", traceback.format_exc())
        return render_template_string(TEMPLATE, error=f"❌ Error during computation: {e}")

"""
This function is called when the download button
is pressed.  This is only possible after running
the computation.
"""
@app.route('/download')
def download():
    if os.path.exists(RESULT_FILE):
        return send_file(RESULT_FILE, as_attachment=True)
    return "No result file available", 404


# ---------------- ROUTE REGISTRATION ----------------
app.add_url_rule("/manual_edit", view_func=manual_edit, methods=["POST"])
app.add_url_rule("/undo", view_func=undo, methods=["POST"])
app.add_url_rule("/undo_to_initial", view_func=undo_to_initial, methods=["POST"])

# ---------------- MAIN ----------------
if __name__ == '__main__':
    app.run(debug=True)

