document.getElementById("forecastForm").addEventListener("submit", function(e) {
    e.preventDefault();

    const product = document.getElementById("product").value;

    fetch("/forecast", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product: product })
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            return;
        }

        const ctx = document.getElementById("forecastChart").getContext("2d");

        new Chart(ctx, {
            type: "line",
            data: {
                labels: data.months,
                datasets: [{
                    label: `Forecast ${data.product}`,
                    data: data.forecast,
                    borderColor: "blue",
                    fill: false
                }]
            }
        });
    });
});
