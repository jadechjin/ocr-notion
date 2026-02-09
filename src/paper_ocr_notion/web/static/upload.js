(function () {
    const dropZone = document.getElementById("drop-zone");
    const fileInput = document.getElementById("file-input");
    const fileListEl = document.getElementById("file-list");
    const uploadBtn = document.getElementById("upload-btn");
    const progressSection = document.getElementById("progress-section");
    const progressList = document.getElementById("progress-list");
    const resultSection = document.getElementById("result-section");
    const resultList = document.getElementById("result-list");

    let selectedFiles = [];

    // --- Drop zone events ---
    dropZone.addEventListener("click", () => fileInput.click());

    dropZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropZone.classList.add("drop-zone--active");
    });

    dropZone.addEventListener("dragleave", () => {
        dropZone.classList.remove("drop-zone--active");
    });

    dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropZone.classList.remove("drop-zone--active");
        addFiles(e.dataTransfer.files);
    });

    fileInput.addEventListener("change", () => {
        addFiles(fileInput.files);
        fileInput.value = "";
    });

    function addFiles(fileList) {
        for (const f of fileList) {
            if (!f.name.toLowerCase().endsWith(".pdf")) continue;
            if (selectedFiles.some((s) => s.name === f.name)) continue;
            selectedFiles.push(f);
        }
        renderFileList();
    }

    function renderFileList() {
        if (selectedFiles.length === 0) {
            fileListEl.hidden = true;
            uploadBtn.hidden = true;
            return;
        }
        fileListEl.hidden = false;
        uploadBtn.hidden = false;
        fileListEl.innerHTML = selectedFiles
            .map(
                (f, i) => `
            <div class="file-item">
                <span class="file-item__name">${f.name}</span>
                <span class="file-item__size">${(f.size / 1024 / 1024).toFixed(1)} MB</span>
                <button class="file-item__remove" data-index="${i}">&times;</button>
            </div>`
            )
            .join("");
        fileListEl.querySelectorAll(".file-item__remove").forEach((btn) => {
            btn.addEventListener("click", () => {
                selectedFiles.splice(parseInt(btn.dataset.index), 1);
                renderFileList();
            });
        });
    }

    // --- Upload ---
    uploadBtn.addEventListener("click", async () => {
        if (selectedFiles.length === 0) return;
        uploadBtn.disabled = true;
        uploadBtn.textContent = "Uploading...";

        const formData = new FormData();
        for (const f of selectedFiles) {
            formData.append("files", f);
        }

        try {
            const resp = await fetch("/api/upload", { method: "POST", body: formData });
            if (!resp.ok) {
                const err = await resp.json();
                alert("Upload failed: " + (err.detail || resp.statusText));
                uploadBtn.disabled = false;
                uploadBtn.textContent = "Upload & Process";
                return;
            }
            const data = await resp.json();
            selectedFiles = [];
            renderFileList();
            pollJob(data.job_id);
        } catch (e) {
            alert("Network error: " + e.message);
            uploadBtn.disabled = false;
            uploadBtn.textContent = "Upload & Process";
        }
    });

    // --- Polling ---
    function pollJob(jobId) {
        progressSection.hidden = false;
        resultSection.hidden = true;
        const MAX_POLL_MS = 10 * 60 * 1000;
        const startTime = Date.now();

        const interval = setInterval(async () => {
            if (Date.now() - startTime > MAX_POLL_MS) {
                clearInterval(interval);
                renderTimeout(jobId);
                uploadBtn.disabled = false;
                uploadBtn.textContent = "Upload & Process";
                return;
            }
            try {
                const resp = await fetch(`/api/jobs/${jobId}`);
                if (!resp.ok) return;
                const job = await resp.json();
                renderProgress(job);

                if (job.status === "done" || job.status === "failed") {
                    clearInterval(interval);
                    renderResults(job);
                    uploadBtn.disabled = false;
                    uploadBtn.textContent = "Upload & Process";
                }
            } catch (e) {
                // retry on next interval
            }
        }, 2000);
    }

    function renderTimeout(jobId) {
        resultSection.hidden = false;
        resultList.innerHTML = `
            <div class="result-item">
                <span style="color:#e74c3c">Processing timed out after 10 minutes. Job ID: ${jobId}</span>
                <br><span style="color:#999">The job may still be running on the server. Refresh the page to check.</span>
            </div>`;
    }

    function renderProgress(job) {
        progressList.innerHTML = job.results
            .map(
                (r) => `
            <div class="progress-item">
                <strong>${r.filename}</strong>
                <span class="progress-item__status status--${r.status}">${r.status}</span>
                ${r.stage ? `<span style="color:#999;font-size:0.85rem"> - ${r.stage}</span>` : ""}
            </div>`
            )
            .join("");
    }

    function renderResults(job) {
        resultSection.hidden = false;
        resultList.innerHTML = job.results
            .map(
                (r) => `
            <div class="result-item">
                <strong>${r.filename}</strong>
                <span class="progress-item__status status--${r.status}">${r.status}</span>
                ${r.notion_page_url ? `<br><a href="${r.notion_page_url}" target="_blank">Open in Notion</a>` : ""}
                ${r.error ? `<br><span style="color:#e74c3c">${r.error}</span>` : ""}
            </div>`
            )
            .join("");
    }
})();
