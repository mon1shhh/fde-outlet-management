
function captureLocation() {

    return new Promise((resolve) => {

        if (!navigator.geolocation) {
            resolve({ error: "Location not supported" });
            return;
        }

        navigator.geolocation.getCurrentPosition(

            function (position) {

                resolve({
                    latitude: position.coords.latitude,
                    longitude: position.coords.longitude,
                    accuracy: position.coords.accuracy
                });

            },

            function (error) {

                resolve({
                    error: error.message
                });

            },

            {
                enableHighAccuracy: true,
                timeout: 15000,
                maximumAge: 0
            }
        );

    });

}


document.querySelectorAll(".start-visit").forEach(function (button) {

    button.addEventListener("click", async function () {

        if (!confirm("Start this outlet visit?")) {
            return;
        }

        button.disabled = true;
        button.textContent = "Requesting GPS...";

        try {

            const location = await captureLocation();

            if (location.error) {

                const proceed = confirm(
                    "Location could not be captured. " +
                    "Continue with location evidence unavailable?"
                );

                if (!proceed) {
                    return;
                }

            }

            button.textContent = "Starting visit...";

            const response = await fetch(
                button.dataset.checkinUrl,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify(location)
                }
            );

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.error || "Check-in failed");
            }

            alert(
                "Visit started successfully.\n" +
                "Location evidence: " + result.location_status
            );

            window.location.reload();

        } catch (error) {

            alert(error.message);

        } finally {

            button.disabled = false;
            button.textContent = "Start visit";

        }

    });

});

const visitForm = document.getElementById("visit-form");

if (visitForm) {

    visitForm.addEventListener("submit", async function (event) {

        event.preventDefault();

        const formData = new FormData(visitForm);

        const responses = formData.getAll("response");

        const notes = formData.get("notes").trim();

        const action = formData.get("follow_up_action").trim();

        const dueDate = formData.get("due_date");

        if (responses.includes("Follow-up required") && !action) {

            alert("Please describe the required follow-up action.");
            return;

        }

        if (dueDate && !action) {

            alert("Enter a follow-up action before selecting its due date.");
            return;

        }

        if (!confirm("Complete this outlet visit?")) {
            return;
        }

        const button = document.getElementById("complete-visit");

        button.disabled = true;
        button.textContent = "Capturing checkout GPS...";

        try {

            const location = await captureLocation();

            if (location.error) {

                const proceed = confirm(
                    "Checkout GPS is unavailable. Continue anyway?"
                );

                if (!proceed) {
                    return;
                }

            }

            button.textContent = "Saving visit...";

            const response = await fetch(
                visitForm.dataset.checkoutUrl,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        responses: responses,
                        notes: notes,
                        follow_up_action: action,
                        due_date: dueDate,
                        location: location
                    })
                }
            );

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.error || "Checkout failed.");
            }

            alert(
                "Visit completed successfully.\n" +
                "Duration: " + result.duration_minutes + " minutes\n" +
                "Location: " + result.location_status
            );

            window.location.href = visitForm.dataset.returnUrl;

        } catch (error) {

            alert(error.message);

        } finally {

            button.disabled = false;
            button.textContent = "Complete visit";

        }

    });

}
