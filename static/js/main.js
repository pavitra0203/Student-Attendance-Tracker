// Frontend dashboard control script

document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const systemTimeSpan = document.getElementById('timeString');
    const resetSessionBtn = document.getElementById('resetSessionBtn');
    
    // Modal dialog elements
    const registerDialog = document.getElementById('registerDialog');
    const openRegisterModalBtn = document.getElementById('openRegisterModalBtn');
    const closeRegisterModalBtn = document.getElementById('closeRegisterModalBtn');
    const cancelRegisterBtn = document.getElementById('cancelRegisterBtn');
    const registerForm = document.getElementById('registerForm');
    const studentNameInput = document.getElementById('studentNameInput');
    
    // Live stream overlays
    const statusOverlay = document.getElementById('statusOverlay');
    const overlaySpinner = document.getElementById('overlaySpinner');
    const overlayTitle = document.getElementById('overlayTitle');
    const overlayMessage = document.getElementById('overlayMessage');
    const overlayProgressBar = document.getElementById('overlayProgressBar');
    
    // Stats cards
    const activeCountSpan = document.getElementById('activeCount');
    const presentCountSpan = document.getElementById('presentCount');
    const registeredCountSpan = document.getElementById('registeredCount');
    
    // Table body
    const attendanceTableBody = document.getElementById('attendanceTableBody');

    // System Time Clock
    function updateClock() {
        const now = new Date();
        const timeStr = now.toLocaleTimeString();
        systemTimeSpan.textContent = timeStr;
    }
    setInterval(updateClock, 1000);
    updateClock();

    // --- Modal Logic with Light Dismiss Fallback ---
    
    // Open Dialog
    openRegisterModalBtn.addEventListener('click', () => {
        studentNameInput.value = '';
        registerDialog.showModal();
    });

    // Close Dialog Helpers
    const closeDialog = () => registerDialog.close();
    closeRegisterModalBtn.addEventListener('click', closeDialog);
    cancelRegisterBtn.addEventListener('click', closeDialog);

    // Fallback for light-dismiss on backdrop click (if closedby is not supported)
    if (!('closedBy' in HTMLDialogElement.prototype)) {
        registerDialog.addEventListener('click', (event) => {
            if (event.target !== registerDialog) return;

            const rect = registerDialog.getBoundingClientRect();
            const isClickInside = (
                rect.top <= event.clientY &&
                event.clientY <= rect.top + rect.height &&
                rect.left <= event.clientX &&
                event.clientX <= rect.left + rect.width
            );

            if (!isClickInside) {
                closeDialog();
            }
        });
    }

    // --- Form Registration & Status Polling ---
    let pollInterval = null;

    registerForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const name = studentNameInput.value.trim();
        if (!name) return;

        closeDialog();

        // Show webcam capture overlay
        showOverlay("Starting Capture...", "Initializing camera stream", 0);

        try {
            const response = await fetch('/api/register', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name: name })
            });
            const data = await response.json();

            if (data.success) {
                // Begin polling status
                startStatusPolling();
            } else {
                hideOverlay();
                alert(data.message || "Failed to trigger registration.");
            }
        } catch (error) {
            hideOverlay();
            console.error("Error registering student:", error);
            alert("Network connection error during registration.");
        }
    });

    function showOverlay(title, message, progressPercent) {
        statusOverlay.classList.remove('hidden');
        overlayTitle.textContent = title;
        overlayMessage.textContent = message;
        overlayProgressBar.style.width = `${progressPercent}%`;
        
        // Show/hide spinner based on whether we are training (processing) or capturing
        if (title.includes("Training")) {
            overlaySpinner.classList.remove('hidden');
        } else {
            overlaySpinner.classList.add('hidden'); // No spinner on capture to make it look clean
        }
    }

    function hideOverlay() {
        statusOverlay.classList.add('hidden');
    }

    function startStatusPolling() {
        if (pollInterval) clearInterval(pollInterval);
        
        pollInterval = setInterval(async () => {
            try {
                const response = await fetch('/api/status');
                const status = await response.json();

                if (status.capture_mode) {
                    // Currently capturing frames
                    const percent = Math.round((status.captured_count / status.target_capture_count) * 100);
                    showOverlay(
                        `Capturing Faces: ${status.captured_count}/${status.target_capture_count}`,
                        "Slowly turn your head left, right, and smile",
                        percent
                    );
                } else if (status.is_training) {
                    // Currently training model in background
                    showOverlay(
                        "Training AI Classifier...",
                        status.training_progress || "Optimizing Keras Neural Net layers",
                        100
                    );
                } else {
                    // Finished!
                    clearInterval(pollInterval);
                    pollInterval = null;
                    hideOverlay();
                    
                    // Trigger sound/alert or visual cue
                    console.log("Registration process completed successfully.");
                    fetchAttendance();
                    fetchRegisteredCount();
                }
            } catch (error) {
                console.error("Error polling registration status:", error);
            }
        }, 300);
    }

    // --- Stats & Attendance List Fetching ---

    async function fetchRegisteredCount() {
        try {
            const response = await fetch('/api/students');
            const students = await response.json();
            registeredCountSpan.textContent = students.length;
        } catch (error) {
            console.error("Error fetching registered students:", error);
        }
    }

    const TARGET_CLASS_MINUTES = 60.0; // 1-hour class

    async function fetchAttendance() {
        try {
            const response = await fetch('/api/attendance');
            const records = await response.json();

            // Aggregates for stats cards
            let activeCount = 0;
            
            if (records.length === 0) {
                attendanceTableBody.innerHTML = `
                    <tr class="empty-state">
                        <td colspan="5">
                            <div class="empty-state-content">
                                <i class="fa-solid fa-users-viewfinder"></i>
                                <p>No students detected yet in this session.</p>
                            </div>
                        </td>
                    </tr>
                `;
                activeCountSpan.textContent = "0";
                presentCountSpan.textContent = "0";
                return;
            }

            presentCountSpan.textContent = records.length;

            let tbodyHtml = '';
            records.forEach(rec => {
                const statusClass = rec.status === "Active" ? "badge-active" : "badge-away";
                const statusIcon = rec.status === "Active" ? "fa-solid fa-circle-play" : "fa-solid fa-circle-pause";
                
                if (rec.status === "Active") {
                    activeCount++;
                }

                // Calculate progress bar percentage relative to target class duration
                const progressPercent = Math.min((rec.minutes / TARGET_CLASS_MINUTES) * 100, 100);
                
                tbodyHtml += `
                    <tr>
                        <td>
                            <div class="student-name">${rec.name}</div>
                        </td>
                        <td>
                            <span class="badge ${statusClass}">
                                <i class="${statusIcon}"></i> ${rec.status}
                            </span>
                        </td>
                        <td class="time-str">${rec.check_in.split(' ')[1]}</td>
                        <td class="time-str">${rec.last_seen.split(' ')[1]}</td>
                        <td>
                            <div class="attendance-progress">
                                <div class="progress-track">
                                    <div class="progress-bar" style="width: ${progressPercent}%"></div>
                                </div>
                                <div class="progress-text">${rec.duration_str}</div>
                            </div>
                        </td>
                    </tr>
                `;
            });

            attendanceTableBody.innerHTML = tbodyHtml;
            activeCountSpan.textContent = activeCount;
        } catch (error) {
            console.error("Error fetching attendance data:", error);
        }
    }

    // --- Reset Session Controller ---
    resetSessionBtn.addEventListener('click', async () => {
        if (!confirm("Are you sure you want to reset the current class session? This will clear all attendance records and minutes accumulated so far.")) {
            return;
        }

        try {
            const response = await fetch('/api/session/reset', { method: 'POST' });
            const data = await response.json();
            if (data.success) {
                fetchAttendance();
            } else {
                alert("Failed to reset session.");
            }
        } catch (error) {
            console.error("Error resetting session:", error);
            alert("Network error. Reset failed.");
        }
    });

    // Start Polling Loops
    fetchRegisteredCount();
    fetchAttendance();
    
    // Poll attendance records every 1.5 seconds
    setInterval(fetchAttendance, 1500);
    // Poll registered counts occasionally
    setInterval(fetchRegisteredCount, 10000);
    
    // Check initial status on load to resume overlay if page is refreshed during training
    startStatusPolling();
});
