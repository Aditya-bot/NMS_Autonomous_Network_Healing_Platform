# Autonomous Network Network-Healing Platform Simulator

An intelligent network simulation system that automatically detects and mitigates DDoS attacks using Machine Learning (Isolation Forest algorithm).

## Features

- **Real-time Anomaly Detection**: ML-powered detection using Isolation Forest
- **Automated Remediation**: Automatic IP blocking and backend scaling
- **Live Dashboard**: Beautiful web interface with real-time metrics
- **Adaptive Learning**: System improves detection sensitivity based on outcomes
- **Load Balancing**: Round-robin distribution across multiple backends
- **Prometheus Metrics**: Standard metrics collection from all backends

## Prerequisites

- Python 3.8 or higher
- pip (Python package manager)
- A modern web browser (Chrome, Firefox, Edge, Safari)

## Quick Start

### 1. Clone or Download

Download all files and organize them in this structure:

```
self-healing-network/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── dashboard.js
├── templates/
│   └── dashboard.html
└── output/
```

### 2. Set Up Virtual Environment

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the Application

```bash
python app.py
```

### 5. Access the Dashboard

Open your browser and navigate to:
```
http://localhost:5000/dashboard
```

## What to Expect

The simulation runs automatically with these phases:

1. **Phase 1 (0-20s)**: Baseline collection
   - Normal traffic patterns established
   - ML model trains on baseline data
   - ~10 requests/second from legitimate users

2. **Phase 2 (~22s)**: Attack begins
   - DDoS attack launches (300 req/s)
   - Requests spike dramatically
   - System detects anomaly

3. **Phase 3 (24-26s)**: Remediation
   - Attacker IP blocked automatically
   - Compromised backend replaced
   - Additional capacity added
   - Traffic normalizes

4. **Phase 4 (40-70s)**: Recovery
   - System stabilizes
   - Adaptive learning adjusts sensitivity
   - Final metrics plotted

## Dashboard Components

### Statistics Cards
- **Total Requests**: Cumulative request count
- **Total Errors**: Cumulative error count
- **Error Rate**: Percentage of failed requests
- **Active Backends**: Number of running server instances

### Real-time Charts
- **Request Rate**: Traffic volume over time
- **Error Rate**: Error frequency visualization

### System Status
- **Backend Servers**: Live list of all active backends
- **Blocked IPs**: List of blocked attacker addresses
- **Event Log**: Chronological system actions with color coding:
  - 🔴 Red: Anomalies and attacks
  - 🟠 Orange: IP blocking actions
  - 🟢 Green: Scaling operations
  - 🔵 Blue: Informational events

## Configuration

Edit these parameters in `app.py` to customize the simulation:

```python
# Attack parameters
ATTACKER_RATE_ATTACK = 300    # Attack requests per second
ATTACK_DURATION = 18          # Attack duration in seconds

# Monitoring parameters
MONITOR_INTERVAL = 2          # Metrics collection interval
BASELINE_DURATION = 20        # Baseline learning period

# Infrastructure
NUM_BACKENDS = 3              # Initial backend server count
LB_PORT = 5000               # Load balancer port
```

## Output Files

The system generates these files in the `output/` directory:

- `metrics_log.csv`: Time-series request and error data
- `ml_metrics_log.csv`: ML model evaluation data
- `timeline.csv`: Backend and blacklist state over time
- `monitor_actions.csv`: Detailed remediation actions
- `metrics_plot.png`: Final visualization graphs

## Troubleshooting

### Port Already in Use
If port 5000 is taken, the system will automatically find free ports. Check console output for actual ports used.

### Module Not Found
Make sure your virtual environment is activated:
```bash
# Check if (venv) appears in terminal
# If not, activate again:
source venv/bin/activate  # macOS/Linux
venv\Scripts\activate     # Windows
```

### Dashboard Not Loading
1. Verify Flask server started successfully
2. Check console for errors
3. Try accessing: `http://127.0.0.1:5000/dashboard`
4. Clear browser cache

### Charts Not Displaying
Ensure you have internet connection as Chart.js loads from CDN.

## Testing Different Scenarios

### Modify Attack Intensity
```python
# Stronger attack
ATTACKER_RATE_ATTACK = 500

# Weaker attack
ATTACKER_RATE_ATTACK = 100
```

### Change Detection Sensitivity
```python
# In MLMonitor class
self.contamination = 0.1  # More sensitive (default: 0.05)
```

### Adjust Backend Count
```python
NUM_BACKENDS = 5  # Start with more backends
```

## Technical Details

### ML Model
- **Algorithm**: Isolation Forest (unsupervised learning)
- **Purpose**: Detect anomalous traffic patterns
- **Training**: Baseline legitimate traffic
- **Adaptation**: Dynamic contamination factor adjustment

### Architecture
- **Load Balancer**: Round-robin request distribution
- **Backends**: Flask servers with Prometheus metrics
- **Monitor**: Threaded metrics collector with ML evaluation
- **UI**: Real-time WebSocket-like polling (2s intervals)

### Remediation Strategy
When anomaly detected:
1. Block attacker IP address
2. Remove potentially compromised backend
3. Spin up replacement backend
4. Add extra capacity (scale up)
5. Verify recovery
6. Adjust ML sensitivity

## Contributing

Feel free to modify and extend this project:
- Add more sophisticated attack patterns
- Implement different ML algorithms
- Create health checks for backends
- Add geographic distribution simulation
- Implement cost modeling for scaling decisions

## 📝 License

This is a demonstration project for educational purposes.

## Acknowledgments

Built with:
- Flask (Web framework)
- scikit-learn (ML library)
- Chart.js (Visualization)
- Tailwind CSS (Styling)
- Prometheus (Metrics)

---

**Happy Testing!**

For questions or issues, check the console output for detailed logging.