// Chart.js configuration
const chartConfig = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
        legend: {
            display: false
        }
    },
    scales: {
        y: {
            beginAtZero: true,
            grid: {
                color: 'rgba(148, 163, 184, 0.1)'
            },
            ticks: {
                color: '#94a3b8'
            }
        },
        x: {
            grid: {
                color: 'rgba(148, 163, 184, 0.1)'
            },
            ticks: {
                color: '#94a3b8',
                maxRotation: 0,
                autoSkip: true,
                maxTicksLimit: 10
            }
        }
    }
};

// Initialize charts
const reqCtx = document.getElementById('reqChart').getContext('2d');
const errCtx = document.getElementById('errChart').getContext('2d');

const reqChart = new Chart(reqCtx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [{
            label: 'Requests',
            data: [],
            borderColor: 'rgb(34, 211, 238)',
            backgroundColor: 'rgba(34, 211, 238, 0.1)',
            borderWidth: 2,
            tension: 0.4,
            fill: true,
            pointRadius: 0,
            pointHoverRadius: 4
        }]
    },
    options: chartConfig
});

const errChart = new Chart(errCtx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [{
            label: 'Errors',
            data: [],
            borderColor: 'rgb(251, 146, 60)',
            backgroundColor: 'rgba(251, 146, 60, 0.1)',
            borderWidth: 2,
            tension: 0.4,
            fill: true,
            pointRadius: 0,
            pointHoverRadius: 4
        }]
    },
    options: chartConfig
});

// Event color mapping
const eventColors = {
    'anomaly': 'bg-red-900/80 text-red-200 border-red-700',
    'block': 'bg-orange-900/80 text-orange-200 border-orange-700',
    'scale': 'bg-green-900/80 text-green-200 border-green-700',
    'info': 'bg-blue-900/80 text-blue-200 border-blue-700'
};

// Control functions
async function startSimulation() {
    try {
        const response = await fetch('/api/start', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            console.log('Simulation started');
        }
    } catch (error) {
        console.error('Error starting simulation:', error);
    }
}

async function stopSimulation() {
    try {
        const response = await fetch('/api/stop', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            console.log('Simulation stopped');
        }
    } catch (error) {
        console.error('Error stopping simulation:', error);
    }
}

async function resetSimulation() {
    try {
        const response = await fetch('/api/reset', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            console.log('Simulation reset');
            // Clear charts
            reqChart.data.labels = [];
            reqChart.data.datasets[0].data = [];
            reqChart.update();
            errChart.data.labels = [];
            errChart.data.datasets[0].data = [];
            errChart.update();
        }
    } catch (error) {
        console.error('Error resetting simulation:', error);
    }
}

// Update dashboard
async function updateDashboard() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();

        // Update stats
        document.getElementById('totalReqs').textContent = data.stats.total_requests.toLocaleString();
        document.getElementById('totalErrs').textContent = data.stats.total_errors.toLocaleString();
        document.getElementById('errRate').textContent = data.stats.error_rate + '%';
        document.getElementById('backends').textContent = data.backends.length;

        // Update status indicator
        const statusIndicator = document.getElementById('statusIndicator');
        const startBtn = document.getElementById('startBtn');
        const stopBtn = document.getElementById('stopBtn');
        
        if (data.is_running) {
            statusIndicator.className = 'px-4 py-2 bg-green-600 rounded-lg text-sm font-semibold flex items-center gap-2';
            statusIndicator.innerHTML = '<div class="w-2 h-2 bg-white rounded-full animate-pulse"></div><span>RUNNING</span>';
            startBtn.classList.add('hidden');
            stopBtn.classList.remove('hidden');
        } else if (data.simulation_started) {
            statusIndicator.className = 'px-4 py-2 bg-slate-600 rounded-lg text-sm font-semibold flex items-center gap-2';
            statusIndicator.innerHTML = '<div class="w-2 h-2 bg-slate-400 rounded-full"></div><span>COMPLETED</span>';
            startBtn.classList.remove('hidden');
            stopBtn.classList.add('hidden');
        } else {
            statusIndicator.className = 'px-4 py-2 bg-slate-600 rounded-lg text-sm font-semibold flex items-center gap-2';
            statusIndicator.innerHTML = '<div class="w-2 h-2 bg-slate-400 rounded-full"></div><span>READY</span>';
            startBtn.classList.remove('hidden');
            stopBtn.classList.add('hidden');
        }

        // Update charts
        if (data.metrics && data.metrics.length > 0) {
            const labels = data.metrics.map(m => m.timestamp);
            const requests = data.metrics.map(m => m.requests);
            const errors = data.metrics.map(m => m.errors);

            // Keep last 30 data points
            const maxPoints = 30;
            reqChart.data.labels = labels.slice(-maxPoints);
            reqChart.data.datasets[0].data = requests.slice(-maxPoints);
            reqChart.update('none');

            errChart.data.labels = labels.slice(-maxPoints);
            errChart.data.datasets[0].data = errors.slice(-maxPoints);
            errChart.update('none');
        }

        // Update backend list
        const backendList = document.getElementById('backendList');
        if (data.backends.length > 0) {
            backendList.innerHTML = data.backends.map(backend => `
                <div class="bg-slate-900/50 border border-slate-700 rounded-lg p-3 flex items-center justify-between hover:border-green-500 transition-colors">
                    <div class="flex items-center gap-3">
                        <div class="w-2 h-2 bg-green-400 rounded-full animate-pulse"></div>
                        <span class="font-mono text-sm font-semibold">${backend.id}</span>
                    </div>
                    <div class="text-right">
                        <span class="text-xs text-slate-400">Port: <span class="text-slate-300">${backend.port}</span></span>
                    </div>
                </div>
            `).join('');
        } else {
            backendList.innerHTML = '<p class="text-slate-400 text-sm">No backends running</p>';
        }

        // Update blocked IPs
        const blockedList = document.getElementById('blockedList');
        if (data.blocked_ips && data.blocked_ips.length > 0) {
            blockedList.innerHTML = data.blocked_ips.map(blocked => `
                <div class="bg-slate-900/50 border border-slate-700 rounded-lg p-3 flex items-center justify-between hover:border-red-500 transition-colors">
                    <div class="flex items-center gap-3">
                        <div class="text-red-400">🚫</div>
                        <span class="font-mono text-sm">${blocked.ip}</span>
                    </div>
                    <span class="text-xs text-slate-400">${blocked.time}</span>
                </div>
            `).join('');
        } else {
            blockedList.innerHTML = '<p class="text-slate-400 text-sm">No IPs blocked yet</p>';
        }

        // Update event log
        const eventLog = document.getElementById('eventLog');
        if (data.events && data.events.length > 0) {
            eventLog.innerHTML = data.events.slice(0, 50).map(event => {
                const colorClass = eventColors[event.type] || eventColors.info;
                return `
                    <div class="${colorClass} border rounded-lg p-3 flex items-start justify-between gap-4 hover:scale-[1.01] transition-transform">
                        <p class="font-medium flex-1 text-sm">${event.message}</p>
                        <span class="text-xs opacity-75 whitespace-nowrap">${event.time}</span>
                    </div>
                `;
            }).join('');
        } else {
            eventLog.innerHTML = '<p class="text-slate-400 text-sm">Waiting for events...</p>';
        }

    } catch (error) {
        console.error('Error fetching dashboard data:', error);
    }
}

// Initial update and set interval
updateDashboard();
setInterval(updateDashboard, 2000);

// Add event listeners to buttons
document.getElementById('startBtn').addEventListener('click', startSimulation);
document.getElementById('stopBtn').addEventListener('click', stopSimulation);
document.getElementById('resetBtn').addEventListener('click', resetSimulation);

// Add some visual feedback on load
window.addEventListener('load', () => {
    document.body.style.opacity = '0';
    setTimeout(() => {
        document.body.style.transition = 'opacity 0.5s';
        document.body.style.opacity = '1';
    }, 100);
});