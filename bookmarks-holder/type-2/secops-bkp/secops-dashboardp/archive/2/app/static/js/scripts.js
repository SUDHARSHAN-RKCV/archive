//app/static/js/scripts.js
document.addEventListener('DOMContentLoaded', function () {
  const toggleBtn = document.getElementById("toggleBtn");
  const sidebar = document.getElementById("sidebar");

  toggleBtn.addEventListener("click", function () {
    sidebar.classList.toggle("collapsed");

    // Collapse all dropdown menus inside the sidebar
    const dropdowns = sidebar.querySelectorAll(".collapse.show");
    dropdowns.forEach((dropdown) => {
      new bootstrap.Collapse(dropdown, { toggle: true }).hide();
    });
  });
});

// Populate SSC card
fetch("/api/ssc")
  .then((res) => res.json())
  .then((data) => {
    document.getElementById("ssc-name").textContent = data.name;
    document.getElementById("ssc-grade").textContent = data.grade;
    document.getElementById("ssc-score").textContent = data.score;
    document.getElementById("ssc-issues").textContent = data.issues.join(", ");
    document.getElementById("ssc-factors").textContent = data.factors.join(", ");
  });

// Chart
fetch("/api/chart")
  .then((res) => res.json())
  .then((data) => {
    const ctx = document.getElementById("barChart").getContext("2d");
    new Chart(ctx, {
      type: "bar",
      data: {
        labels: data.map((d) => d.country),
        datasets: [
          {
            label: "Allows",
            data: data.map((d) => d.allows),
            backgroundColor: "rgba(75, 192, 192, 0.6)",
            borderRadius: 8,
          },
          {
            label: "Deny",
            data: data.map((d) => d.deny),
            backgroundColor: "rgba(255, 99, 132, 0.6)",
            borderRadius: 8,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  });

// Download modal form
document.getElementById("downloadForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);
  fetch("/api/download", {
    method: "POST",
    body: formData,
  })
    .then((res) => res.blob())
    .then((blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "data.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
    });
});
