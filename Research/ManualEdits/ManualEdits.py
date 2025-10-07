from flask import Flask, request, send_file, jsonify
import pandas as pd
import io

app = Flask(__name__)

current_df = None
uploaded_filename = None
edit_history = []

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Professor Assigner</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
</head>
<body class="container py-4">
    <h2 class="mb-3">Upload Schedule File</h2>
    <form method="POST" enctype="multipart/form-data" class="mb-4">
        <input type="file" name="file" accept=".xlsx,.xls" class="form-control mb-2" required>
        <button type="submit" class="btn btn-primary">Upload</button>
    </form>

    <div id="tableContainer">{table_html}</div>

    {download_button}

    <hr>

    {manual_edit_form}
</body>
</html>
"""

MANUAL_EDIT_FORM = """
<h3>Manual Edits: Remove, Replace, or Assign ADJUNCT</h3>
<form id="editForm" class="mt-3">
    <div class="mb-3">
        <label for="section" class="form-label">Section Name</label>
        <input type="text" class="form-control" id="section" placeholder="e.g. CIS 350 - 01" required>
    </div>

    <div class="mb-3">
        <label for="actionType" class="form-label">Action</label>
        <select id="actionType" class="form-select" onchange="toggleProfessorInput()">
            <option value="replace" selected>Replace Professor</option>
            <option value="remove">Remove Professor</option>
            <option value="adjunct">Replace with ADJUNCT</option>
        </select>
    </div>

    <div class="mb-3" id="professorInputGroup">
        <label for="new_professor" class="form-label">New Professor Name</label>
        <input type="text" class="form-control" id="new_professor" placeholder="e.g. Dr. Smith">
    </div>

    <button type="button" class="btn btn-warning" onclick="submitEdit()">Apply Change</button>
    <button type="button" class="btn btn-secondary" onclick="undoEdit()">Undo Last Edit</button>
</form>

<div id="responseArea" class="mt-3"></div>

<script>
function toggleProfessorInput() {
    const action = document.getElementById("actionType").value;
    const group = document.getElementById("professorInputGroup");
    group.style.display = (action === "replace") ? "block" : "none";
}

async function submitEdit() {
    const section = document.getElementById("section").value.trim();
    const actionType = document.getElementById("actionType").value;
    const new_professor = document.getElementById("new_professor").value.trim();
    const responseArea = document.getElementById("responseArea");
    responseArea.innerHTML = "<em>Processing...</em>";

    const res = await fetch("/manual_edit", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ section, actionType, new_professor })
    });
    const data = await res.json();

    if (data.error) {
        responseArea.innerHTML = `<div class='alert alert-danger'>${data.error}</div>`;
    } else {
        let warnHTML = "";
        if (data.warnings && data.warnings.length > 0) {
            warnHTML = "<ul>" + data.warnings.map(w => `<li>${w}</li>`).join("") + "</ul>";
        }
        document.getElementById("tableContainer").innerHTML = data.table_html;
        responseArea.innerHTML = `<div class='alert alert-success'>${data.message}</div>${warnHTML}`;
    }
}

async function undoEdit() {
    const res = await fetch("/undo", {method: "POST"});
    const data = await res.json();
    document.getElementById("tableContainer").innerHTML = data.table_html;
    document.getElementById("responseArea").innerHTML =
        `<div class='alert alert-info'>${data.message}</div>`;
}
</script>
"""


@app.route("/", methods=["GET", "POST"])
def index():
    global current_df, uploaded_filename
    table_html = ""
    download_button = ""

    if request.method == "POST":
        file = request.files["file"]
        if file:
            uploaded_filename = file.filename
            current_df = pd.read_excel(file)

            if "ID" not in current_df.columns:
                current_df.insert(0, "ID", range(1, len(current_df) + 1))

            table_html = "<h3>Schedule:</h3>" + current_df.to_html(
                classes="table table-bordered table-striped",
                index=False
            )

            download_button = """
            <form method="GET" action="/download">
                <button type="submit" class="btn btn-success mt-3">Download Schedule</button>
            </form>
            """

    return HTML_TEMPLATE.format(
        table_html=table_html,
        download_button=download_button,
        manual_edit_form=MANUAL_EDIT_FORM
    )


@app.route("/manual_edit", methods=["POST"])
def manual_edit():
    global current_df, edit_history
    if current_df is None:
        return jsonify({"error": "No file uploaded yet."}), 400

    data = request.get_json()
    section = data.get("section")
    actionType = data.get("actionType")
    new_professor = data.get("new_professor", "").strip()

    if not section:
        return jsonify({"error": "Section name is required."}), 400

    match = current_df["Course and Section"] == section
    if not match.any():
        return jsonify({"error": f"Section '{section}' not found."}), 404

    edit_history.append(current_df.copy())

    old_prof = current_df.loc[match, "Instructor(s)"].iloc[0]

    if actionType == "remove":
        current_df.loc[match, "Instructor(s)"] = "UNASSIGNED"
        action = "removed"
    elif actionType == "adjunct":
        current_df.loc[match, "Instructor(s)"] = "ADJUNCT"
        action = "replaced with 'ADJUNCT'"
    else:
        current_df.loc[match, "Instructor(s)"] = new_professor if new_professor else "UNASSIGNED"
        action = f"replaced with '{new_professor or 'UNASSIGNED'}'"

    warnings = check_constraints(current_df)

    updated_table_html = "<h3>Schedule:</h3>" + current_df.to_html(
        classes="table table-bordered table-striped",
        index=False
    )

    return jsonify({
        "message": f"Professor for '{section}' was {action} (previously '{old_prof}').",
        "warnings": warnings,
        "table_html": updated_table_html
    })


@app.route("/undo", methods=["POST"])
def undo_edit():
    global current_df, edit_history
    if not edit_history:
        return jsonify({"message": "No edits to undo."})
    current_df = edit_history.pop()
    updated_table_html = "<h3>Schedule:</h3>" + current_df.to_html(
        classes="table table-bordered table-striped",
        index=False
    )
    return jsonify({"message": "Last edit undone successfully.", "table_html": updated_table_html})


@app.route("/download")
def download():
    global current_df, uploaded_filename
    if current_df is None:
        return "No file uploaded yet.", 400

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        current_df.to_excel(writer, index=False)
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name=uploaded_filename or "schedule_updated.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def check_constraints(df):
    warnings = []
    dupes = df[df.duplicated(subset=["Instructor(s)", "Course and Section"], keep=False)]
    if not dupes.empty:
        for _, row in dupes.iterrows():
            warnings.append(f"⚠️ Duplicate: {row['Instructor(s)']} teaching {row['Course and Section']} twice.")
    unassigned = df[df["Instructor(s)"].isin(["", "UNASSIGNED", None])]
    if not unassigned.empty:
        for _, row in unassigned.iterrows():
            warnings.append(f"⚠️ No professor assigned for {row['Course and Section']}.")
    return warnings


if __name__ == "__main__":
    app.run(debug=True)

