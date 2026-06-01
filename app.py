from flask import Flask, render_template, request, jsonify
import pandas as pd
import smtplib
import ssl
import os
import threading
import time
from datetime import datetime

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders


app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
EMPLOYEE_FILE = "employees.xlsx"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
RECIPIENT_FOLDER = "uploads/recipients"
ATTACHMENT_FOLDER = "uploads/attachments"

os.makedirs(RECIPIENT_FOLDER, exist_ok=True)
os.makedirs(ATTACHMENT_FOLDER, exist_ok=True)

campaign_status = {
    "running": False,
    "total": 0,
    "sent": 0,
    "failed": 0,
    "logs": []
}


# -------------------------------
# Replace placeholders
# -------------------------------

def personalize_text(text, row):

    result = text

    for column in row.index:
        placeholder = f"{{{{{column}}}}}"

        value = str(row[column])

        result = result.replace(
            placeholder,
            value
        )

    return result


# -------------------------------
# Send single email
# -------------------------------

def send_email(
        provider,
        sender_email,
        password,
        receiver_email,
        subject,
        body,
        attachment_paths
):

    if provider == "gmail":
        smtp_server = "smtp.gmail.com"
        port = 587

    elif provider == "outlook":
        smtp_server = "smtp.office365.com"
        port = 587

    else:
        raise Exception("Invalid provider")

    message = MIMEMultipart()

    message["From"] = sender_email
    message["To"] = receiver_email
    message["Subject"] = subject

    message.attach(
        MIMEText(body, "html")
    )

    # Attach files
    for file_path in attachment_paths:

        with open(file_path, "rb") as attachment:

            part = MIMEBase(
                "application",
                "octet-stream"
            )

            part.set_payload(
                attachment.read()
            )

        encoders.encode_base64(part)

        part.add_header(
            "Content-Disposition",
            f'attachment; filename="{os.path.basename(file_path)}"'
        )

        message.attach(part)

    context = ssl.create_default_context()

    with smtplib.SMTP(
            smtp_server,
            port
    ) as server:

        server.starttls(
            context=context
        )

        server.login(
            sender_email,
            password
        )

        server.sendmail(
            sender_email,
            receiver_email,
            message.as_string()
        )


# -------------------------------
# Bulk sender
# -------------------------------

def send_campaign(
        recipient_path,
        provider,
        sender_email,
        password,
        subject_template,
        body_template,
        attachment_paths
):

    global campaign_status

    try:
        employees = pd.read_excel(
            recipient_path
        )
    except Exception as e:
        campaign_status["running"] = False
        campaign_status["logs"].append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "recipient": "System",
            "status": "failed",
            "error": f"Failed to load recipient file: {str(e)}"
        })
        return

    campaign_status["running"] = True
    campaign_status["total"] = len(employees)
    campaign_status["sent"] = 0
    campaign_status["failed"] = 0
    campaign_status["logs"] = []

    campaign_status["logs"].append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "recipient": "System",
        "status": "info",
        "error": f"Starting campaign. Total recipients: {len(employees)}"
    })

    for _, row in employees.iterrows():
        recipient = "Unknown"
        try:
            recipient = str(row.get("Email", "")).strip()
            if not recipient or "@" not in recipient:
                raise Exception("Missing or invalid email address")

            subject = personalize_text(
                subject_template or "",
                row
            )

            body = personalize_text(
                body_template or "",
                row
            )

            send_email(
                provider,
                sender_email,
                password,
                recipient,
                subject,
                body,
                attachment_paths
            )

            campaign_status["sent"] += 1
            campaign_status["logs"].append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "recipient": recipient,
                "status": "sent",
                "error": ""
            })

        except Exception as e:
            campaign_status["failed"] += 1
            campaign_status["logs"].append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "recipient": recipient,
                "status": "failed",
                "error": str(e)
            })
            print(f"Error sending to {recipient}: {e}")

    campaign_status["running"] = False
    campaign_status["logs"].append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "recipient": "System",
        "status": "info",
        "error": f"Campaign finished. Sent: {campaign_status['sent']}, Failed: {campaign_status['failed']}"
    })


@app.route(
    "/validate-recipients",
    methods=["POST"]
)
def validate_recipients():

    file = request.files.get(
        "recipient_file"
    )

    if not file:

        return jsonify({
            "success": False,
            "error": "No file uploaded"
        })

    try:

        df = pd.read_excel(file)

        if "Email" not in df.columns:

            return jsonify({
                "success": False,
                "error": "Email column missing"
            })

        return jsonify({

            "success": True,

            "recipient_count":
                len(df),

            "columns":
                list(df.columns)

        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        })

# -------------------------------
# Dashboard
# -------------------------------

@app.route("/")
def index():

    try:

        employees = pd.read_excel(
            EMPLOYEE_FILE
        )

        recipient_count = len(
            employees
        )

    except:

        recipient_count = 0

    return render_template(
        "index.html",
        recipient_count=recipient_count
    )


# -------------------------------
# Send Campaign
# -------------------------------

@app.route(
    "/send",
    methods=["POST"]
)
def send():
    global campaign_status

    if campaign_status["running"]:
        return jsonify({
            "status": "error",
            "message": "A campaign is already running"
        })

    provider = request.form.get("provider")
    sender_email = request.form.get("email")
    password = request.form.get("password")
    subject = request.form.get("subject")
    body = request.form.get("body")

    recipient_file = request.files.get("recipient_file")
    if not recipient_file or recipient_file.filename == "":
        return jsonify({
            "status": "error",
            "message": "Please upload a recipient Excel file first"
        })

    # Save recipient file
    recipient_filename = f"recipients_{int(time.time())}.xlsx"
    recipient_path = os.path.join(RECIPIENT_FOLDER, recipient_filename)
    recipient_file.save(recipient_path)

    # Save attachments
    files = request.files.getlist("attachments")
    attachment_paths = []
    for file in files:
        if file.filename == "":
            continue
        path = os.path.join(ATTACHMENT_FOLDER, file.filename)
        file.save(path)
        attachment_paths.append(path)

    # Reset campaign status and initialize
    campaign_status = {
        "running": True,
        "total": 0,
        "sent": 0,
        "failed": 0,
        "logs": [{
            "time": datetime.now().strftime("%H:%M:%S"),
            "recipient": "System",
            "status": "info",
            "error": "Initializing campaign..."
        }]
    }

    # Start thread with the correct 7 arguments!
    thread = threading.Thread(
        target=send_campaign,
        args=(
            recipient_path,
            provider,
            sender_email,
            password,
            subject,
            body,
            attachment_paths
        )
    )
    thread.start()

    return jsonify({
        "status": "success",
        "message": "Campaign started successfully!"
    })


# -------------------------------
# Status Polling
# -------------------------------

@app.route("/status", methods=["GET"])
def status():
    global campaign_status
    return jsonify(campaign_status)


# -------------------------------
# Preview
# -------------------------------

@app.route(
    "/preview",
    methods=["POST"]
)
def preview():

    subject_template = request.form.get(
        "subject"
    )

    body_template = request.form.get(
        "body"
    )

    file = request.files.get("recipient_file")
    if not file:
        return jsonify({
            "success": False,
            "error": "Please upload a recipient Excel file first"
        })

    try:
        employees = pd.read_excel(file)
        if len(employees) == 0:
            return jsonify({
                "success": False,
                "error": "The uploaded Excel file is empty"
            })

        first_row = employees.iloc[0]

        preview_subject = personalize_text(
            subject_template or "",
            first_row
        )

        preview_body = personalize_text(
            body_template or "",
            first_row
        )

        return jsonify({
            "success": True,
            "recipient": str(first_row.get("Email", "N/A")),
            "subject": preview_subject,
            "body": preview_body,
            "total_recipients": len(employees)
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": f"Failed to parse Excel file: {str(e)}"
        })


# -------------------------------

if __name__ == "__main__":

    app.run(
        debug=True
    )