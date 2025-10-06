from flask import Flask, request, send_file
import pandas as pd
import io

app = Flask(__name__)

# HTML template with a Save button if a file was uploaded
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

    {table_html}

    {download_button}
</body>
</html>
"""

# Store the last uploaded file in memory (not persistent)
current_df = None
uploaded_filename = None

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
            
            # Modification here

            table_html = "<h3>Schedule:</h3>" + current_df.to_html(
                classes="table table-bordered table-striped",
                index=False
            )

            # Show download button
            download_button = """
            <form method="GET" action="/download">
                <button type="submit" class="btn btn-success mt-3">Download Schedule</button>
            </form>
            """

    return HTML_TEMPLATE.format(table_html=table_html, download_button=download_button)

@app.route("/download")
def download():
    global current_df, uploaded_filename
    if current_df is None:
        return "No file uploaded yet.", 400

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        current_df.toexcel(writer, index=False)
        output.seek(0)

    # Send the file back as a download
    return send_file(
        io.BytesIO(uploaded_file_data),
        as_attachment=True,
        download_name=uploaded_filename or "download.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

if __name__ == "__main__":
    app.run(debug=True)

