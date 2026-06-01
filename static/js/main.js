// ---------------------
// Quill Initialization
// ---------------------

const quill = new Quill('#editor', {
    theme: 'snow',

    placeholder: 'Write your email here...',

    modules: {
        toolbar: [
            ['bold', 'italic', 'underline'],

            [{ header: [1, 2, 3, false] }],

            [
                { list: 'ordered' },
                { list: 'bullet' }
            ],

            ['link'],

            ['clean']
        ]
    }
});


// ---------------------
// Excel Upload
// ---------------------

document
    .getElementById('recipientFile')
    .addEventListener('change', async function () {

        const file = this.files[0];

        if (!file) return;

        const formData = new FormData();

        formData.append(
            'recipient_file',
            file
        );

        const response = await fetch(
            '/validate-recipients',
            {
                method: 'POST',
                body: formData
            }
        );

        const data = await response.json();

        if (!data.success) {

            alert(data.error);

            return;
        }

        document
            .getElementById('recipientInfo')
            .classList.remove('d-none');

        document
            .getElementById('variablesSection')
            .classList.remove('d-none');

        document
            .getElementById('recipientCount')
            .innerText =
            `${data.recipient_count} Recipients`;

        document
            .getElementById('uploadedFileName')
            .innerText =
            file.name;

        const variableList =
            document.getElementById(
                'variablesList'
            );

        variableList.innerHTML = '';

        data.columns.forEach(column => {

            if (
                column.toLowerCase() === 'email'
            )
                return;

            const chip =
                document.createElement('span');

            chip.className =
                'variable-chip';

            chip.innerText =
                `{{${column}}}`;

            chip.dataset.variable =
                `{{${column}}}`;

            variableList.appendChild(
                chip
            );
        });
    });


// ---------------------
// Variable Insert
// ---------------------

document.addEventListener(
    'click',
    function (e) {

        if (
            e.target.classList.contains(
                'variable-chip'
            )
        ) {

            const variable =
                e.target.dataset.variable;

            const range =
                quill.getSelection(true);

            quill.insertText(
                range.index,
                variable
            );
        }
    }
);

// ---------------------
// Preview Button
// ---------------------

document
    .getElementById('previewBtn')
    .addEventListener(
        'click',
        async function () {

            const recipientFile =
                document.getElementById(
                    'recipientFile'
                ).files[0];

            if (!recipientFile) {
                alert('Please select a recipient Excel file first.');
                return;
            }

            const formData = new FormData();
            formData.append(
                'subject',
                document.getElementById('subject').value
            );
            formData.append(
                'body',
                quill.root.innerHTML
            );
            formData.append(
                'recipient_file',
                recipientFile
            );

            try {
                const response = await fetch('/preview', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();

                if (!data.success) {
                    alert(data.error || 'Failed to generate preview.');
                    return;
                }

                document.getElementById('previewContent').innerHTML = `
                    <div class="mb-3">
                        <strong>Total Recipients Detected:</strong> 
                        <span class="badge bg-info">${data.total_recipients}</span>
                    </div>
                    <div class="mb-3">
                        <strong>Test Recipient Email:</strong> <code>${data.recipient}</code>
                    </div>
                    <hr>
                    <div class="mb-3">
                        <strong>Subject:</strong> ${data.subject}
                    </div>
                    <hr>
                    <div class="preview-body-container p-3 rounded bg-dark border text-white" style="max-height: 400px; overflow-y: auto;">
                        ${data.body}
                    </div>
                `;

                const modal = new bootstrap.Modal(
                    document.getElementById('previewModal')
                );
                modal.show();
            } catch (e) {
                alert('An error occurred while loading the preview: ' + e.message);
            }
        }
    );


// ---------------------
// Send Emails
// ---------------------

let statusInterval = null;

function startPollingStatus() {
    if (statusInterval) clearInterval(statusInterval);
    
    const statusSection = document.getElementById('statusSection');
    statusSection.classList.remove('d-none');
    
    statusInterval = setInterval(async () => {
        try {
            const response = await fetch('/status');
            const data = await response.json();
            
            const progressBar = document.getElementById('campaignProgressBar');
            const progressPercentage = document.getElementById('progressPercentage');
            const campaignStatusText = document.getElementById('campaignStatusText');
            
            const statTotal = document.getElementById('statTotal');
            const statSent = document.getElementById('statSent');
            const statFailed = document.getElementById('statFailed');
            const logsContainer = document.getElementById('campaignLogs');
            
            statTotal.innerText = data.total;
            statSent.innerText = data.sent;
            statFailed.innerText = data.failed;
            
            const percentage = data.total > 0 ? Math.round(((data.sent + data.failed) / data.total) * 100) : 0;
            progressBar.style.width = `${percentage}%`;
            progressBar.setAttribute('aria-valuenow', percentage);
            progressPercentage.innerText = `${percentage}%`;
            
            if (data.running) {
                campaignStatusText.innerText = "Running";
                campaignStatusText.className = "badge bg-primary";
            } else {
                campaignStatusText.innerText = "Finished";
                campaignStatusText.className = "badge bg-success";
                clearInterval(statusInterval);
                statusInterval = null;
            }
            
            if (data.logs && data.logs.length > 0) {
                logsContainer.innerHTML = '';
                data.logs.forEach(log => {
                    const logEl = document.createElement('div');
                    logEl.className = `log-entry log-${log.status}`;
                    
                    let prefix = ">";
                    if (log.status === "sent") prefix = "✓";
                    else if (log.status === "failed") prefix = "✗";
                    else if (log.status === "info") prefix = "ℹ";
                    
                    let logText = `[${log.time}] ${prefix} ${log.recipient}`;
                    if (log.error) {
                        logText += ` - Error: ${log.error}`;
                    } else if (log.status === "sent") {
                        logText += ` - Sent successfully`;
                    }
                    
                    logEl.innerText = logText;
                    logsContainer.appendChild(logEl);
                });
                
                logsContainer.scrollTop = logsContainer.scrollHeight;
            }
        } catch (error) {
            console.error("Error polling campaign status:", error);
        }
    }, 1000);
}

document
    .getElementById('sendBtn')
    .addEventListener(
        'click',
        async function () {
            const provider = document.getElementById('provider').value;
            const email = document.getElementById('email').value.trim();
            const password = document.getElementById('password').value;
            const subject = document.getElementById('subject').value.trim();
            const body = quill.root.innerHTML.trim();
            const recipientFile = document.getElementById('recipientFile').files[0];

            if (!email) {
                alert('Please enter your sender email address.');
                return;
            }
            if (!password) {
                alert('Please enter your App Password.');
                return;
            }
            if (!recipientFile) {
                alert('Please upload a recipient Excel file.');
                return;
            }
            if (!subject) {
                alert('Please specify a subject (placeholders allowed).');
                return;
            }

            const formData = new FormData();
            formData.append('provider', provider);
            formData.append('email', email);
            formData.append('password', password);
            formData.append('subject', subject);
            formData.append('body', body);
            formData.append('recipient_file', recipientFile);

            const attachments = document.getElementById('attachments').files;
            for (let i = 0; i < attachments.length; i++) {
                formData.append('attachments', attachments[i]);
            }

            try {
                const response = await fetch('/send', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();

                if (data.status === "error") {
                    alert(data.message);
                    return;
                }

                startPollingStatus();
            } catch (e) {
                alert('Failed to start campaign: ' + e.message);
            }
        }
    );

// ---------------------
// Initialize on Page Load
// ---------------------
window.addEventListener('DOMContentLoaded', async () => {
    try {
        const response = await fetch('/status');
        const data = await response.json();
        if (data.running) {
            startPollingStatus();
        }
    } catch (e) {
        console.error("Error checking initial status on page load:", e);
    }
});

