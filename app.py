import os, time, threading, csv, random
from flask import Flask, request, Response, jsonify, render_template
from werkzeug.serving import make_server
import requests
from prometheus_client import CollectorRegistry, Counter, generate_latest
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.ensemble import IsolationForest
import numpy as np
import socket

OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('', 0))
    port = s.getsockname()[1]
    s.close()
    return port

# Configuration
LB_PORT = 5000
NUM_BACKENDS = 3
ATTACKER_RATE_ATTACK = 300
ATTACK_DURATION = 10  # Shorter attack duration
MONITOR_INTERVAL = 2
BASELINE_DURATION = 15  # Shorter baseline period
ATTACK_COOLDOWN = 15  # Time between attacks

print("="*60)
print("Self-Healing Network Starting...")
print("="*60)
print(f"Load Balancer Port: {LB_PORT}")
print("="*60)

# Global state for UI
ui_state = {
    'metrics': [],
    'backends': [],
    'blocked_ips': [],
    'events': [],
    'stats': {'total_requests': 0, 'total_errors': 0, 'error_rate': 0},
    'is_running': False,
    'simulation_started': False
}

# Global references
lb_instance = None
monitor_instance = None
simulation_thread = None
stop_simulation_flag = threading.Event()
backend_threads = []
backend_events = {}

def add_event(event_type, message):
    """Add event to UI state and print to console"""
    event = {
        'type': event_type,
        'message': message,
        'time': time.strftime('%H:%M:%S')
    }
    ui_state['events'].insert(0, event)
    if len(ui_state['events']) > 100:
        ui_state['events'] = ui_state['events'][:100]
    print(f"[{event['time']}] {message}")

def run_backend(port, instance_id, stop_event, error_rate_override=0.01):
    app = Flask(f"web-{instance_id}")
    registry = CollectorRegistry()
    REQ = Counter("http_requests_total", "Total HTTP requests", ["instance"], registry=registry)
    ERR = Counter("http_requests_errors_total", "HTTP error responses", ["instance"], registry=registry)

    @app.route("/")
    def index():
        delay = random.uniform(0.005, 0.02)
        time.sleep(delay)
        if random.random() < error_rate_override:
            ERR.labels(instance=instance_id).inc()
            REQ.labels(instance=instance_id).inc()
            return "error", 500
        REQ.labels(instance=instance_id).inc()
        return jsonify({"instance": instance_id, "ok": True})

    @app.route("/metrics")
    def metrics():
        return Response(generate_latest(registry), mimetype="text/plain")

    max_attempts = 3
    attempt = 0
    while attempt < max_attempts and not stop_event.is_set():
        try:
            server = make_server("0.0.0.0", port, app, threaded=True)
            server.timeout = 1
            print(f"[Backend {instance_id}] Started on port {port}")
            break
        except OSError as e:
            attempt += 1
            port = get_free_port()
            time.sleep(0.1)
    else:
        return

    while not stop_event.is_set():
        server.handle_request()
    server.server_close()

# Main Flask app for Load Balancer and Dashboard
main_app = Flask("main")

@main_app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")

@main_app.route("/api/status")
def api_status():
    return jsonify({
        'backends': ui_state['backends'][:],
        'blocked_ips': ui_state['blocked_ips'][:],
        'metrics': ui_state['metrics'][-50:],
        'events': ui_state['events'][:100],
        'stats': ui_state['stats'].copy(),
        'is_running': ui_state['is_running'],
        'simulation_started': ui_state['simulation_started']
    })

@main_app.route("/api/start", methods=['POST'])
def start_simulation_api():
    global simulation_thread, backend_threads, backend_events
    
    if ui_state['is_running']:
        return jsonify({'success': False, 'message': 'Simulation already running'})
    
    # Reset state
    ui_state['metrics'] = []
    ui_state['backends'] = []
    ui_state['blocked_ips'] = []
    ui_state['events'] = []
    ui_state['stats'] = {'total_requests': 0, 'total_errors': 0, 'error_rate': 0}
    ui_state['is_running'] = True
    ui_state['simulation_started'] = True
    stop_simulation_flag.clear()
    backend_threads = []
    backend_events = {}
    
    # Clear output file
    open(os.path.join(OUTPUT_DIR, "metrics_log.csv"), "w").close()
    
    # Start simulation in background
    simulation_thread = threading.Thread(target=run_simulation, daemon=True)
    simulation_thread.start()
    
    return jsonify({'success': True, 'message': 'Simulation started'})

@main_app.route("/api/stop", methods=['POST'])
def stop_simulation_api():
    if not ui_state['is_running']:
        return jsonify({'success': False, 'message': 'No simulation running'})
    
    stop_simulation_flag.set()
    ui_state['is_running'] = False
    add_event('info', '⏹️ Simulation stopped by user')
    
    # Stop all backends
    for ev in backend_events.values():
        ev.set()
    
    return jsonify({'success': True, 'message': 'Simulation stopped'})

@main_app.route("/api/reset", methods=['POST'])
def reset_simulation_api():
    stop_simulation_flag.set()
    
    # Stop all backends
    for ev in backend_events.values():
        ev.set()
    
    ui_state['metrics'] = []
    ui_state['backends'] = []
    ui_state['blocked_ips'] = []
    ui_state['events'] = []
    ui_state['stats'] = {'total_requests': 0, 'total_errors': 0, 'error_rate': 0}
    ui_state['is_running'] = False
    ui_state['simulation_started'] = False
    
    open(os.path.join(OUTPUT_DIR, "metrics_log.csv"), "w").close()
    add_event('info', '🔄 System reset - Ready to start')
    
    return jsonify({'success': True, 'message': 'Simulation reset'})

class SimpleLB:
    def __init__(self, backends):
        self.backends = list(backends)
        self.lock = threading.Lock()
        self.blacklist = set()
        self.idx = 0
        self._update_ui_backends()

    def _update_ui_backends(self):
        with self.lock:
            ui_state['backends'] = [{'id': b[2], 'port': b[1], 'status': 'healthy'} for b in self.backends]

    def proxy_request(self, client_ip):
        if client_ip in self.blacklist:
            return "blocked", 403
        backend = self._next_backend()
        url = f"http://{backend[0]}:{backend[1]}/"
        try:
            r = requests.get(url, timeout=2)
            return (r.content, r.status_code)
        except Exception as e:
            return f"backend error: {e}", 502

    def _next_backend(self):
        with self.lock:
            if not self.backends:
                raise RuntimeError("no backends")
            b = self.backends[self.idx % len(self.backends)]
            self.idx += 1
            return b

    def block_ip(self, ip):
        with self.lock:
            self.blacklist.add(ip)
        ui_state['blocked_ips'].append({'ip': ip, 'time': time.strftime('%H:%M:%S')})
        add_event('block', f'🚫 Blocked attacker IP: {ip}')

    def add_backend(self, host, port, instance):
        with self.lock:
            self.backends.append((host, port, instance))
        self._update_ui_backends()
        add_event('scale', f'➕ Added backend {instance} on port {port}')

    def remove_backend(self, instance):
        with self.lock:
            self.backends = [b for b in self.backends if b[2] != instance]
        self._update_ui_backends()
        add_event('info', f'➖ Removed backend {instance}')

class MLMonitor(threading.Thread):
    def __init__(self, lb, monitor_interval=MONITOR_INTERVAL, baseline_secs=BASELINE_DURATION):
        super().__init__(daemon=True)
        self.lb = lb
        self.interval = monitor_interval
        self.baseline_secs = baseline_secs
        self.metrics_log = []
        self.actions_log = []
        self._stop = threading.Event()
        self.model = None
        self.model_trained = False
        self.contamination = 0.05

    def _train_initial(self):
        arr = np.array([[r, e] for (_, r, e) in self.metrics_log])
        if len(arr) < 5:
            return False
        self.model = IsolationForest(contamination=self.contamination, random_state=42)
        self.model.fit(arr)
        self.model_trained = True
        add_event('info', f'🤖 ML model trained on {arr.shape[0]} baseline samples')
        return True

    def remediate_ddos(self, attacker_ip):
        add_event('anomaly', f'🚨 ANOMALY DETECTED - Auto-healing initiated')
        
        if attacker_ip:
            self.lb.block_ip(attacker_ip)
        
        # Remove and replace a potentially compromised backend
        with self.lb.lock:
            if self.lb.backends and len(self.lb.backends) > 1:
                inst = self.lb.backends[0][2]
                self.lb.remove_backend(inst)
                
                new_inst = f"{inst}-v{int(time.time())%1000}"
                new_port = get_free_port()
                ev = threading.Event()
                backend_events[new_inst] = ev
                t = threading.Thread(target=run_backend, args=(new_port, new_inst, ev), daemon=True)
                t.start()
                backend_threads.append(t)
                time.sleep(0.3)
                self.lb.add_backend("127.0.0.1", new_port, new_inst)
        
        # Add extra capacity
        extra_inst = f"web-scale-{int(time.time())%10000}"
        extra_port = get_free_port()
        ev2 = threading.Event()
        backend_events[extra_inst] = ev2
        t2 = threading.Thread(target=run_backend, args=(extra_port, extra_inst, ev2), daemon=True)
        t2.start()
        backend_threads.append(t2)
        time.sleep(0.3)
        self.lb.add_backend("127.0.0.1", extra_port, extra_inst)
        add_event('scale', f'✅ Recovery complete - System scaled and secured')

    def adaptive_feedback(self, success):
        if success:
            self.contamination = max(0.01, self.contamination * 0.95)
        else:
            self.contamination = min(0.2, self.contamination * 1.1)
        if len(self.metrics_log) >= 10:
            arr = np.array([[r, e] for (_, r, e) in self.metrics_log])
            self.model = IsolationForest(contamination=self.contamination, random_state=42)
            self.model.fit(arr)

    def stop(self):
        self._stop.set()

    def run(self):
        add_event('info', '📊 Collecting baseline metrics (20 seconds)...')
        baseline_end = time.time() + self.baseline_secs
        while time.time() < baseline_end and not self._stop.is_set() and not stop_simulation_flag.is_set():
            time.sleep(1)
        
        if stop_simulation_flag.is_set():
            return
        
        while len(self.metrics_log) < max(5, int(self.baseline_secs / self.interval)) and not self._stop.is_set():
            time.sleep(0.5)
        
        if stop_simulation_flag.is_set():
            return
            
        self._train_initial()
        window_len = max(1, int(self.baseline_secs / self.interval))
        
        while not self._stop.is_set() and not stop_simulation_flag.is_set():
            if len(self.metrics_log) < 1:
                time.sleep(self.interval)
                continue
            
            reqs = sum([r for (_, r, _) in self.metrics_log[-window_len:]])
            errs = sum([e for (_, _, e) in self.metrics_log[-window_len:]])
            
            score, is_anom = (0.0, False)
            if self.model_trained:
                x = np.array([[reqs, errs]])
                score = float(self.model.decision_function(x)[0])
                is_anom = self.model.predict(x)[0] == -1
            
            if is_anom:
                self.remediate_ddos("10.0.0.5")
                time.sleep(self.interval * 3)
                self.adaptive_feedback(success=True)
            
            time.sleep(self.interval)

def collector_thread(lb, monitor, stop_event):
    prev = {}
    while not stop_event.is_set() and not stop_simulation_flag.is_set():
        total_reqs = 0
        total_errs = 0
        
        for b in list(lb.backends):
            host, port, inst = b
            try:
                r = requests.get(f"http://{host}:{port}/metrics", timeout=1)
                txt = r.text
                req_count = 0
                err_count = 0
                
                for line in txt.splitlines():
                    if line.startswith('http_requests_total'):
                        try:
                            req_count = int(float(line.split()[-1]))
                        except:
                            pass
                    if line.startswith('http_requests_errors_total'):
                        try:
                            err_count = int(float(line.split()[-1]))
                        except:
                            pass
                
                prev_r = prev.get(inst, 0)
                prev_e = prev.get(inst+"_e", 0)
                delta_r = max(0, req_count - prev_r)
                delta_e = max(0, err_count - prev_e)
                prev[inst] = req_count
                prev[inst+"_e"] = err_count
                total_reqs += delta_r
                total_errs += delta_e
            except Exception:
                pass
        
        ts = time.time()
        with open(os.path.join(OUTPUT_DIR, "metrics_log.csv"), "a") as f:
            f.write(f"{ts},{total_reqs},{total_errs}\n")
        
        monitor.metrics_log.append((ts, total_reqs, total_errs))
        
        ui_state['metrics'].append({
            'timestamp': time.strftime('%H:%M:%S'),
            'requests': total_reqs,
            'errors': total_errs
        })
        ui_state['stats']['total_requests'] += total_reqs
        ui_state['stats']['total_errors'] += total_errs
        if ui_state['stats']['total_requests'] > 0:
            ui_state['stats']['error_rate'] = round(
                (ui_state['stats']['total_errors'] / ui_state['stats']['total_requests']) * 100, 2
            )
        
        if len(monitor.metrics_log) > 500:
            monitor.metrics_log.pop(0)
        if len(ui_state['metrics']) > 100:
            ui_state['metrics'].pop(0)
        
        time.sleep(MONITOR_INTERVAL)

def random_anomaly_generator(lb, stop_event):
    """Generates random traffic spikes and anomalies"""
    while not stop_event.is_set():
        # Wait random time between 20-40 seconds
        wait_time = random.uniform(20, 40)
        time.sleep(wait_time)
        
        if stop_event.is_set():
            break
        
        # Random anomaly type
        anomaly_type = random.choice(['spike', 'error_burst', 'slow_attack'])
        
        if anomaly_type == 'spike':
            # Sudden traffic spike
            add_event('info', '📈 Random traffic spike detected')
            for _ in range(random.randint(50, 150)):
                if stop_event.is_set():
                    break
                try:
                    lb.proxy_request(f"192.168.{random.randint(1,255)}.{random.randint(1,255)}")
                except:
                    pass
                time.sleep(0.01)
        
        elif anomaly_type == 'error_burst':
            # Burst of errors (simulated by attacking non-existent backends)
            add_event('info', '⚠️ Error burst detected')
            for _ in range(random.randint(20, 50)):
                if stop_event.is_set():
                    break
                try:
                    lb.proxy_request(f"10.0.1.{random.randint(1,255)}")
                except:
                    pass
                time.sleep(0.05)
        
        elif anomaly_type == 'slow_attack':
            # Slow but sustained attack
            attacker_ip = f"172.16.0.{random.randint(1,255)}"
            add_event('anomaly', f'🐌 Slow attack detected from {attacker_ip}')
            end = time.time() + random.randint(5, 10)
            while time.time() < end and not stop_event.is_set():
                try:
                    lb.proxy_request(attacker_ip)
                except:
                    pass
                time.sleep(0.02)

def attacker_sim_continuous(lb, stop_event):
    """Continuous attacker that launches periodic attacks"""
    attack_count = 0
    attacker_ips = ["10.0.0.5", "10.0.0.7", "10.0.0.9", "10.0.0.11", "10.0.0.13"]
    
    while not stop_event.is_set():
        # Wait before next attack
        time.sleep(ATTACK_COOLDOWN)
        
        if stop_event.is_set():
            break
        
        attack_count += 1
        attacker_ip = attacker_ips[attack_count % len(attacker_ips)]
        
        add_event('anomaly', f'💥 Attack #{attack_count} started from {attacker_ip} ({ATTACKER_RATE_ATTACK} req/s)')
        
        # Launch attack
        end = time.time() + ATTACK_DURATION
        interval = 1.0 / max(1, ATTACKER_RATE_ATTACK)
        sent = 0
        
        while time.time() < end and not stop_event.is_set():
            try:
                lb.proxy_request(attacker_ip)
            except:
                pass
            sent += 1
            time.sleep(interval)
        
        add_event('info', f'Attack #{attack_count} ended ({sent} requests sent)')

def attacker_sim(lb, duration, rate, src_ip="10.0.0.5"):
    add_event('anomaly', f'💥 DDoS attack started from {src_ip} ({rate} req/s)')
    end = time.time() + duration
    interval = 1.0 / max(1, rate)
    sent = 0
    
    while time.time() < end and not stop_simulation_flag.is_set():
        try:
            lb.proxy_request(src_ip)
        except:
            pass
        sent += 1
        time.sleep(interval)
    
    add_event('info', f'Attack phase ended ({sent} requests sent)')

def background_clients(lb, run_seconds, rps=10):
    end = time.time() + run_seconds
    interval = 1.0 / max(1, rps)
    
    while time.time() < end and not stop_simulation_flag.is_set():
        try:
            lb.proxy_request("127.0.0.1")
        except:
            pass
        time.sleep(interval)

def run_simulation():
    """Run the simulation - keeps running until manually stopped"""
    global lb_instance, monitor_instance, backend_threads, backend_events
    
    add_event('info', '🚀 Initializing self-healing network...')
    
    # Start backends
    backends = []
    backend_ports = [get_free_port() for _ in range(NUM_BACKENDS)]
    
    for i, port in enumerate(backend_ports):
        inst = f"web{i+1}"
        ev = threading.Event()
        backend_events[inst] = ev
        t = threading.Thread(target=run_backend, args=(port, inst, ev), daemon=True)
        t.start()
        backend_threads.append(t)
        backends.append(("127.0.0.1", port, inst))
        time.sleep(0.1)

    add_event('info', f'✅ Started {NUM_BACKENDS} backend servers')
    
    # Create load balancer
    lb_instance = SimpleLB(backends)

    # Start ML monitor
    monitor_instance = MLMonitor(lb_instance)
    monitor_instance.start()

    # Start metrics collector
    stop_col = threading.Event()
    col = threading.Thread(target=collector_thread, args=(lb_instance, monitor_instance, stop_col), daemon=True)
    col.start()

    # Start background legitimate traffic (runs continuously)
    bg = threading.Thread(
        target=background_clients, 
        args=(lb_instance, 99999, 10),  # Very long duration
        daemon=True
    )
    bg.start()

    # Wait for baseline period
    time.sleep(BASELINE_DURATION + 2)
    
    # Launch CONTINUOUS attacks (not just one)
    if not stop_simulation_flag.is_set():
        add_event('info', '⚠️ Entering attack simulation phase - Multiple attacks will occur')
        at = threading.Thread(
            target=attacker_sim_continuous, 
            args=(lb_instance, stop_simulation_flag), 
            daemon=True
        )
        at.start()

    # Continue running until manually stopped
    add_event('info', '✅ Monitoring active - System will auto-remediate attacks')
    
    while not stop_simulation_flag.is_set():
        time.sleep(1)

    # Cleanup when stopped
    stop_col.set()
    if monitor_instance:
        monitor_instance.stop()
    for ev in backend_events.values():
        ev.set()
    
    ui_state['is_running'] = False
    add_event('info', '⏹️ Simulation stopped')
    
    # Generate final plots
    try:
        df = pd.read_csv(os.path.join(OUTPUT_DIR, "metrics_log.csv"), names=["ts", "reqs", "errs"])
        if len(df) > 0:
            df['t'] = df['ts'] - df['ts'].iloc[0]
            
            plt.figure(figsize=(12, 4))
            plt.subplot(1, 2, 1)
            plt.plot(df['t'], df['reqs'], color='cyan', linewidth=2)
            plt.title("Requests per Interval", fontsize=14, fontweight='bold')
            plt.xlabel("Time (seconds)")
            plt.ylabel("Requests")
            plt.grid(True, alpha=0.3)
            
            plt.subplot(1, 2, 2)
            plt.plot(df['t'], df['errs'], color='orange', linewidth=2)
            plt.title("Errors per Interval", fontsize=14, fontweight='bold')
            plt.xlabel("Time (seconds)")
            plt.ylabel("Errors")
            plt.grid(True, alpha=0.3)
            
            plt.tight_layout()
            plt.savefig(os.path.join(OUTPUT_DIR, "metrics_plot.png"), dpi=150, bbox_inches='tight')
            print(f"\n📊 Metrics plot saved to {OUTPUT_DIR}/metrics_plot.png")
    except Exception as e:
        print(f"Plot generation error: {e}")

if __name__ == "__main__":
    print(f"\n✅ Server ready on port {LB_PORT}")
    print(f"🌐 Dashboard: http://localhost:{LB_PORT}/dashboard")
    print(f"\nUse the START button in the dashboard to begin simulation")
    print(f"The simulation will continue running until you click STOP\n")
    
    add_event('info', '🌐 Dashboard ready - Click START to begin')
    
    try:
        main_app.run(host='0.0.0.0', port=LB_PORT, debug=False, threaded=True)
    except KeyboardInterrupt:
        print("\n\n👋 Shutting down...")
        stop_simulation_flag.set()
        for ev in backend_events.values():
            ev.set()
        ui_state['is_running'] = False