from flask import Flask, request
import pandas as pd

app = Flask(__name__)

# HTML template as a Python string
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Excel Viewer</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
</head>
<body class="container py-4">
    <h2 class="mb-3">Upload and View Excel File</h2>
    <form method="POST" enctype="multipart/form-data" class="mb-4">
        <input type="file" name="file" accept=".xlsx,.xls" class="form-control mb-2" required>
        <button type="submit" class="btn btn-primary">Upload</button>
    </form>

    {table_html}
</body>
</html>
"""

@app.route("/", methods=["GET", "POST"])
def index():
    table_html = ""
    if request.method == "POST":
        file = request.files["file"]
        if file:
            # Read Excel file into a pandas DataFrame
            df = pd.read_excel(file)
            # Convert DataFrame to HTML table with Bootstrap styling
            table_html = "<h3>Excel Data:</h3>" + df.to_html(
                classes="table table-bordered table-striped",
                index=False
            )
    return HTML_TEMPLATE.format(table_html=table_html)

if __name__ == "__main__":
    app.run(debug=True)

