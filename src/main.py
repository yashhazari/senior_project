from flask import Flask, render_template_string, request, send_file
import os
import pandas as pd
import tempfile
import traceback
import backend_solver
import data_process
import helper_calculations

from manual_edits import init_manual_edits, render_editable_table, manual_edit, undo

app = Flask(__name__)

UPLOAD_FOLDER = tempfile.mkdtemp()
RESULT_FILE = os.path.join(UPLOAD_FOLDER, "result_output.xlsx")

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

    <form
      action="/compute"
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
      <div id="tableWrap" class="table-responsive scroll-wrap" style="max-height:70vh; overflow:auto;">{{ table|safe }}</div>
      {% endfor %}
    </div>

    <div class="mt-3 d-flex gap-2">
      <a href="{{ download_link }}" class="btn btn-success">Download Result File</a>
      <button type="button" class="btn btn-secondary" onclick="undoEdit()">Undo Last Edit</button>
    </div>

    <div id="responseArea" class="mt-3"></div>
    {% endif %}
  </div>

  {% if tables %}
  <script>
    window.toggleProfessorDropdown = function(actionSelectId, profSelectId) {
      const action = document.getElementById(actionSelectId).value;
      const profDD = document.getElementById(profSelectId);
      if (profDD) profDD.style.display = (action === "replace") ? "block" : "none";
    }

    async window.applyEdit = function(section, actionType, profSelectId) {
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

      let res;
try {
  res = await fetch("/manual_edit", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ section, actionType, new_professor })
      });

      const data = await res.json();
      if (data.error) {
        responseArea.innerHTML = `<div class='alert alert-danger'>${data.error}</div>`;
        return;
      }

      // Replace only the table markup so we keep scroll & handlers
      document.getElementById("tableWrap").innerHTML = data.table_html;

      let warnHTML = "";
      if (data.warnings && data.warnings.length > 0) {
        warnHTML = "<ul>" + data.warnings.map(w => `<li>${w}</li>`).join("") + "</ul>";
      }
      responseArea.innerHTML = `<div class='alert alert-success'>${data.message}</div>${warnHTML}`;
    }

    async window.undoEdit = function() {
      let res;
try { res = await fetch("/undo", {method: "POST"}); }
catch (err) {
  console.error("Fetch to /undo failed:", err);
  document.getElementById("responseArea").innerHTML =
    '<div class="alert alert-danger">Network error contacting /undo.</div>';
  return;
}
if (!res.ok) {
  const txt = await res.text().catch(()=>''); 
  console.error("Bad response from /undo:", res.status, txt);
  document.getElementById("responseArea").innerHTML =
    `<div class="alert alert-danger">Undo failed (${res.status}).</div>`;
  return;
}
} catch (err) {
  console.error("Fetch to /manual_edit failed:", err);
  responseArea.innerHTML = '<div class="alert alert-danger">Network error contacting /manual_edit.</div>';
  return;
}
if (!res.ok) {
  const txt = await res.text().catch(()=>''); 
  console.error("Bad response from /manual_edit:", res.status, txt);
  responseArea.innerHTML = `<div class="alert alert-danger">Edit failed (${res.status}).</div>`;
  return;
}
const data = await res.json();
      if (data.table_html) {
        document.getElementById("tableWrap").innerHTML = data.table_html;
      }
      document.getElementById("responseArea").innerHTML =
        `<div class='alert alert-info'>${data.message}</div>`;
    }
  </script>
  {% endif %}
</body>
</html>
"""


@app.route('/')
def index():
    return render_template_string(TEMPLATE)


@app.route('/compute', methods=['POST'])
def compute():
    try:
        sections_file = request.files.get('sections_file')
        prefs_file = request.files.get('prefs_file')
        if not sections_file or not prefs_file:
            return render_template_string(TEMPLATE, error="Please upload both files.")
        sections_path = os.path.join(UPLOAD_FOLDER, sections_file.filename)
        prefs_path = os.path.join(UPLOAD_FOLDER, prefs_file.filename)
        sections_file.save(sections_path)
        prefs_file.save(prefs_path)

        result_path = backend_solver.backend_solver_compute(
            sections_path=sections_path,
            prefs_path=prefs_path,
            output_path=RESULT_FILE
        )
        if not os.path.exists(result_path):
            raise FileNotFoundError("Expected result file not found after computation.")

        df = pd.read_csv(result_path) if result_path.endswith(".csv") else pd.read_excel(result_path)

        prof_df = pd.read_csv(prefs_path) if prefs_path.endswith(".csv") else pd.read_excel(prefs_path)
        prof_col = next((c for c in prof_df.columns if c.lower() in ["name", "professor name", "instructor", "instructor(s)"]), None)
        available_profs = prof_df[prof_col].dropna().map(str).unique().tolist() if prof_col else []

        init_manual_edits(df, available_profs)
        table_html = render_editable_table(df)

        return render_template_string(
            TEMPLATE,
            tables=[table_html],
            download_link='/download'
        )
    except Exception as e:
        print("❌ Error during computation:", traceback.format_exc())
        return render_template_string(TEMPLATE, error=f"❌ Error during computation: {e}")


@app.route('/download')
def download():
    if os.path.exists(RESULT_FILE):
        return send_file(RESULT_FILE, as_attachment=True)
    return "No result file available", 404


app.add_url_rule("/manual_edit", view_func=manual_edit, methods=["POST"])
app.add_url_rule("/undo", view_func=undo, methods=["POST"])


if __name__ == '__main__':
    app.run(debug=True)
from flask import Flask, render_template_string, request, send_file
import os
import pandas as pd
import tempfile
import traceback
import backend_solver
import data_process
import helper_calculations

app = Flask(__name__)

UPLOAD_FOLDER = tempfile.mkdtemp()
RESULT_FILE = os.path.join(UPLOAD_FOLDER, "result_output.xlsx")

# HTML Template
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
</head>
<body class="bg-light">
  <div class="container py-5">
    <h2 class="mb-4 text-center">Course Assignment Solver</h2>

    <form
      action="/compute"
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
      <div class="table-responsive">{{ table|safe }}</div>
      {% endfor %}
    </div>

    <div class="mt-3">
      <a href="{{ download_link }}" class="btn btn-success">Download Result File</a>
    </div>
    {% endif %}
  </div>
</body>
</html>
"""


@app.route('/')
def index():
    return render_template_string(TEMPLATE)


# Function to call functions for constraint solver
# Does some set up work to adjust/use/save file paths
@app.route('/compute', methods=['POST'])
def compute():
    try:
        sections_file = request.files.get('sections_file')
        prefs_file = request.files.get('prefs_file')
        if not sections_file or not prefs_file:
            return render_template_string(TEMPLATE, error="Please upload both files.")
        sections_path = os.path.join(UPLOAD_FOLDER, sections_file.filename)
        prefs_path = os.path.join(UPLOAD_FOLDER, prefs_file.filename)
        sections_file.save(sections_path)
        prefs_file.save(prefs_path)
        result_path = backend_solver.backend_solver_compute(
            sections_path=sections_path,
            prefs_path=prefs_path,
            output_path=RESULT_FILE
        )
        if not os.path.exists(result_path):
            raise FileNotFoundError("Expected result file not found after computation.")
        df = pd.read_csv(result_path) if result_path.endswith(".csv") else pd.read_excel(result_path)
        table_html = df.to_html(classes="table table-bordered table-striped", index=False)
        table_html = f'<div style="max-height:700px; overflow-y:auto;">{table_html}</div>'
        return render_template_string(
            TEMPLATE,
            tables=[table_html],
            download_link='/download'
        )
    except Exception as e:
        print("❌ Error during computation:", traceback.format_exc())
        return render_template_string(TEMPLATE, error=f"❌ Error during computation: {e}")


# Download function
@app.route('/download')
def download():
    if os.path.exists(RESULT_FILE):
        return send_file(RESULT_FILE, as_attachment=True)
    return "No result file available", 404


if __name__ == '__main__':
    app.run(debug=True)


@app.after_request
def add_no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return resp

