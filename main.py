import tkinter as tk
from tkinter import ttk, messagebox
import heapq
import math
import time

# --- LIBRARY GRAFIK ---
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# --- TEMA CAFE ---
THEME = {
    "bg_main": "#3E2723",       
    "bg_panel": "#4E342E",      
    "bg_canvas": "#EFEBE9",     
    "floor": "#D7CCC8",         
    "primary": "#FFB74D",       
    "secondary": "#8D6E63",     
    "text_light": "#FFF3E0",
    "text_dark": "#3E2723",
    "success": "#66BB6A",       
    "busy": "#FF7043",          
}

FONT_HEADER = ("Montserrat", 16, "bold")
FONT_VALUE = ("Consolas", 14, "bold")

# --- CUSTOM RANDOM: MIDDLE SQUARE (Time-Based) ---
class MiddleSquareRandom:
    def __init__(self, seed=None):
        self.n_digits = 8
        self.max_count = 10 ** self.n_digits 
        
        if seed is None:
            self.state = int(time.time_ns()) % self.max_count
        else:
            self.state = int(seed)
            
        if self.state == 0: self.state = 12345678

    def random(self):
        square = self.state ** 2
        target_len = self.n_digits * 2
        s_val = str(square).zfill(target_len)
        start_idx = (len(s_val) - self.n_digits) // 2
        end_idx = start_idx + self.n_digits
        next_val_str = s_val[start_idx : end_idx]
        self.state = int(next_val_str)
        
        if self.state == 0:
            self.state = 5987  
            
        return self.state / self.max_count

    def expovariate(self, lambd):
        u = self.random()
        if u <= 0.0000001: u = 0.0000001
        return -math.log(u) / lambd

# --- ENGINE LOGIC (M/M/1) ---
class SimulationEngine:
    def __init__(self, params=None):
        self.clock = 0.0
        self.server_status = 0
        self.queue = []
        self.event_list = []
        self.time_last_event = 0.0
        self.current_cust_in_service = None 
        
        # Statistik
        self.num_delayed = 0
        self.total_delay = 0.0
        self.area_q = 0.0
        self.area_b = 0.0
        self.served_count = 0
        self.customers_data = [] # Data mentah untuk grafik
        self.last_dn = 0.0 
        
        user_seed = params.get('seed', None)
        self.rng = MiddleSquareRandom(seed=user_seed)
        self.actual_seed = self.rng.state
        
        if params:
            self.generate_random_data(params)
            
        if self.customers_data:
            first_cust = self.customers_data[0]
            heapq.heappush(self.event_list, (first_cust['arrival'], 2, 'ARRIVAL', first_cust))

    def generate_random_data(self, params):
        num = params.get('num')
        avg_arr = params.get('arr')
        avg_srv = params.get('srv')
        
        curr_time = 0.0
        for i in range(num):
            interarrival = self.rng.expovariate(1.0 / avg_arr)
            service_time = self.rng.expovariate(1.0 / avg_srv)
            curr_time += interarrival
            # wait diinisialisasi 0, akan diupdate saat DEPARTURE
            self.customers_data.append({'id': i+1, 'arrival': curr_time, 'service': service_time, 'wait': 0.0, 'done': False})

    def step(self):
        if not self.event_list: return None, "Selesai"

        event_time, _, event_type, customer = heapq.heappop(self.event_list)
        time_since_last = event_time - self.time_last_event
        
        self.area_q += len(self.queue) * time_since_last
        self.area_b += self.server_status * time_since_last
        
        self.clock = event_time
        self.time_last_event = self.clock
        log_msg = ""
        
        if event_type == 'ARRIVAL':
            log_msg = f"Pelanggan #{customer['id']} Masuk"
            
            if self.server_status == 0:
                self.server_status = 1
                self.current_cust_in_service = customer['id']
                self.last_dn = 0.0 
                departure_time = self.clock + customer['service']
                heapq.heappush(self.event_list, (departure_time, 1, 'DEPARTURE', customer))
                customer['wait'] = 0.0
                customer['done'] = True # Mark as calculated
                self.num_delayed += 1
            else:
                self.queue.append(customer)
                
            if customer['id'] < len(self.customers_data):
                next_cust = self.customers_data[customer['id']]
                heapq.heappush(self.event_list, (next_cust['arrival'], 2, 'ARRIVAL', next_cust))

        elif event_type == 'DEPARTURE':
            log_msg = f"Pesanan #{customer['id']} Selesai"
            self.served_count += 1
            customer['done'] = True
            
            if len(self.queue) > 0:
                next_cust = self.queue.pop(0)
                self.current_cust_in_service = next_cust['id']
                delay = self.clock - next_cust['arrival']
                self.last_dn = delay
                self.total_delay += delay
                self.num_delayed += 1
                next_cust['wait'] = delay
                next_cust['done'] = True # Mark as calculated
                
                departure_time = self.clock + next_cust['service']
                heapq.heappush(self.event_list, (departure_time, 1, 'DEPARTURE', next_cust))
                self.server_status = 1
            else:
                self.server_status = 0
                self.current_cust_in_service = None

        return {
            'clock': self.clock, 
            'event': event_type, 
            'event_cust_id': customer['id'],
            'served_id': self.current_cust_in_service,
            'q_len': len(self.queue), 
            'server': self.server_status,
            'area_q': self.area_q, 
            'area_b': self.area_b,
            'total_delay': self.total_delay, 
            'last_dn': self.last_dn,
            'msg': log_msg
        }, "OK"

# --- GUI APLIKASI CAFE ---
class CafeSimulationApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Cafe Simulation: Auto Middle Square")
        self.root.geometry("1200x750")
        self.root.configure(bg=THEME["bg_main"])
        
        self.engine = None
        self.is_auto_running = False 
        self.setup_ui()

    def setup_ui(self):
        main_container = tk.Frame(self.root, bg=THEME["bg_main"])
        main_container.pack(fill="both", expand=True)

        # --- PANEL KIRI ---
        left_panel = tk.Frame(main_container, bg=THEME["bg_panel"], width=320, padx=20, pady=20)
        left_panel.pack(side="left", fill="y")
        left_panel.pack_propagate(False)

        tk.Label(left_panel, text="CAFE NAKOA", font=FONT_HEADER, bg=THEME["bg_panel"], fg=THEME["primary"]).pack(pady=(0, 20))

        input_frame = tk.LabelFrame(left_panel, text=" Setup Parameter ", font=("Segoe UI", 10, "bold"), 
                                    bg=THEME["bg_panel"], fg="white", bd=1, relief="solid")
        input_frame.pack(fill="x", pady=10)

        labels = ["Total Pesanan (N):", "Avg Kedatangan (Mnt):", "Avg Layanan (Mnt):"]
        defaults = ["", "", ""] 
        self.entries = []

        for i, lbl in enumerate(labels):
            tk.Label(input_frame, text=lbl, font=("Segoe UI", 10), bg=THEME["bg_panel"], fg="white").pack(anchor="w", padx=10, pady=(10,0))
            e = tk.Entry(input_frame, font=("Consolas", 12), bg=THEME["text_light"], fg=THEME["text_dark"])
            e.insert(0, defaults[i])
            e.pack(fill="x", padx=10, pady=5)
            self.entries.append(e)

        btn_start = tk.Button(left_panel, text="START / RESET", font=("Segoe UI", 12, "bold"), 
                              bg=THEME["primary"], fg=THEME["text_dark"], command=self.init_simulation, cursor="hand2")
        btn_start.pack(fill="x", pady=20)

        # --- CONTROLS ---
        ctrl_frame = tk.LabelFrame(left_panel, text=" Controls ", bg=THEME["bg_panel"], fg="white", bd=1)
        ctrl_frame.pack(fill="x", pady=10)
        
        self.btn_next = tk.Button(ctrl_frame, text="▶ NEXT STEP", font=("Segoe UI", 10, "bold"), 
                                  bg=THEME["success"], fg="white", state="disabled", command=self.next_step, cursor="hand2")
        self.btn_next.pack(fill="x", padx=10, pady=(15, 5))
        
        self.btn_run_full = tk.Button(ctrl_frame, text="⏩ RUN FULL", font=("Segoe UI", 10, "bold"), 
                                      bg="#FF9800", fg="white", state="disabled", command=self.run_full_simulation, cursor="hand2")
        self.btn_run_full.pack(fill="x", padx=10, pady=5)

        # [NEW] TOMBOL GRAFIK
        self.btn_graph = tk.Button(ctrl_frame, text="📊 LIHAT GRAFIK", font=("Segoe UI", 10, "bold"), 
                                      bg="#2196F3", fg="white", state="disabled", command=self.show_dashboard, cursor="hand2")
        self.btn_graph.pack(fill="x", padx=10, pady=(5, 15))
        
        self.lbl_status = tk.Label(ctrl_frame, text="Cafe Closed", font=("Segoe UI", 10), bg=THEME["bg_panel"], fg=THEME["text_light"], wraplength=280)
        self.lbl_status.pack(pady=(0, 10))

        # --- INFO MAHASISWA ---
        info_frame = tk.Frame(left_panel, bg=THEME["bg_panel"])
        info_frame.pack(side="bottom", fill="x", pady=20)
        
        tk.Label(info_frame, text="--- TENTANG APLIKASI ---", font=("Segoe UI", 8, "bold"), fg="#BCAAA4", bg=THEME["bg_panel"]).pack()
        
        # [SILAKAN GANTI DATA DI SINI]
        info_text = """Simulasi Antrian M/M/1
Metode: Middle Square RNG
        
Nama : [NAMA ANDA]
NIM  : [NIM ANDA]
Kelas: [KELAS ANDA]"""
        
        tk.Label(info_frame, text=info_text, font=("Consolas", 9), fg=THEME["text_light"], bg=THEME["bg_panel"], justify="center").pack(pady=5)

        # --- PANEL KANAN ---
        right_panel = tk.Frame(main_container, bg=THEME["bg_main"], padx=15, pady=15)
        right_panel.pack(side="right", fill="both", expand=True)

        canvas_border = tk.Frame(right_panel, bg="white", bd=1)
        canvas_border.pack(fill="both", expand=True)
        
        self.canvas = tk.Canvas(canvas_border, bg=THEME["bg_canvas"], height=400, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.draw_welcome()

        stats_frame = tk.Frame(right_panel, bg=THEME["bg_main"], pady=10)
        stats_frame.pack(fill="x")

        self.stat_labels = {}
        metrics = [
            ("JAM SIMULASI", "0.00"), ("STATUS BARISTA", "IDLE"),
            ("UTILITAS SERVER", "0.00%"), ("TOTAL DILAYANI", "0"),
            ("AREA UNDER Q(t)", "0.00"), ("AREA UNDER B(t)", "0.00"),
            ("DELAY TIME d(n)", "0.00"), ("RATA ANTRIAN Q(n)", "0.00")
        ]
        
        for i, (k, v) in enumerate(metrics):
            f = tk.Frame(stats_frame, bg="#5D4037", padx=10, pady=5)
            f.grid(row=i//2, column=i%2, sticky="ew", padx=5, pady=5)
            stats_frame.grid_columnconfigure(i%2, weight=1)
            
            tk.Label(f, text=k, font=("Segoe UI", 8), bg="#5D4037", fg=THEME["primary"]).pack(anchor="w")
            l = tk.Label(f, text=v, font=FONT_VALUE, bg="#5D4037", fg="white")
            l.pack(anchor="e")
            self.stat_labels[k] = l

    def init_simulation(self):
        try:
            self.is_auto_running = False 
            
            n_text = self.entries[0].get()
            a_text = self.entries[1].get()
            s_text = self.entries[2].get()

            if not n_text or not a_text or not s_text:
                raise ValueError("Data tidak boleh kosong")

            n = int(n_text)
            a = float(a_text)
            s = float(s_text)
            
            self.engine = SimulationEngine({'num': n, 'arr': a, 'srv': s, 'seed': None})
            
            self.btn_next.config(state="normal", bg=THEME["success"])
            self.btn_run_full.config(state="normal")
            self.btn_graph.config(state="normal") # Enable graph button
            
            current_seed = self.engine.actual_seed
            self.lbl_status.config(text=f"Middle Sq (Time-Based) | Seed: {current_seed}")
            self.draw_cafe_scene(initial=True)
            self.reset_stats()
        except ValueError:
            messagebox.showerror("Error", "Input harus angka valid!")

    def next_step(self):
        if not self.engine: return "Selesai"
        state, status = self.engine.step()
        
        if status == "Selesai":
            self.lbl_status.config(text="Semua pesanan selesai.")
            self.btn_next.config(state="disabled", bg="gray")
            self.btn_run_full.config(state="disabled")
            self.is_auto_running = False
            return "Selesai"

        self.lbl_status.config(text=state['msg'])
        self.update_stats_ui(state)
        self.draw_cafe_scene(state)
        return "Running"

    def run_full_simulation(self):
        self.is_auto_running = True
        self.btn_run_full.config(state="disabled") 
        self.auto_step_loop()

    def auto_step_loop(self):
        if not self.is_auto_running: return
        
        status = self.next_step()
        
        if status != "Selesai":
            # Speed simulasi: 100ms
            self.root.after(100, self.auto_step_loop) 

    # --- FITUR GRAFIK (DASHBOARD) ---
    def show_dashboard(self):
        if not self.engine: return

        # 1. Buat Window Baru (Toplevel)
        dash_window = tk.Toplevel(self.root)
        dash_window.title("Analisis Statistik Cafe")
        dash_window.geometry("900x600")
        dash_window.configure(bg="#EFEBE9")

        # 2. Siapkan Data
        # Filter hanya pelanggan yang sudah selesai/dihitung (done=True) atau setidaknya sudah masuk
        processed_data = [c for c in self.engine.customers_data if c.get('done', False)]
        
        ids = [c['id'] for c in processed_data]
        waits = [c['wait'] for c in processed_data]
        
        # Hitung Utilitas untuk Pie Chart
        current_clock = self.engine.clock
        if current_clock > 0:
            busy_time = self.engine.area_b
            idle_time = current_clock - busy_time
            # Cegah negatif kecil karena floating point
            if idle_time < 0: idle_time = 0
            
            sizes = [busy_time, idle_time]
            labels = ['Busy (Melayani)', 'Idle (Menunggu)']
            colors = [THEME['busy'], THEME['success']]
        else:
            sizes = [0, 1]
            labels = ['Busy', 'Idle']
            colors = ['gray', 'lightgray']

        # 3. Buat Figure Matplotlib
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 8))
        fig.patch.set_facecolor('#EFEBE9') # Background warna cream

        # Grafik 1: Waktu Tunggu per Pelanggan (Line Plot)
        ax1.plot(ids, waits, marker='o', linestyle='-', color=THEME['primary'], linewidth=2)
        ax1.set_title('Waktu Tunggu Pelanggan (Delay Time)', fontsize=12, fontweight='bold', color=THEME['text_dark'])
        ax1.set_xlabel('ID Pelanggan')
        ax1.set_ylabel('Menit')
        ax1.grid(True, linestyle='--', alpha=0.5)
        ax1.set_facecolor('#FFF3E0')

        # Grafik 2: Utilitas Server (Pie Chart)
        ax2.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=90, 
                textprops={'color':"black", 'fontweight':'bold'})
        ax2.set_title('Tingkat Utilitas Barista', fontsize=12, fontweight='bold', color=THEME['text_dark'])

        plt.tight_layout()

        # 4. Tampilkan di Tkinter
        canvas = FigureCanvasTkAgg(fig, master=dash_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=20, pady=20)

    def update_stats_ui(self, state):
        current_clock = state['clock']
        self.stat_labels["JAM SIMULASI"].config(text=f"{current_clock:.2f}")
        
        b_txt = "BREWING..." if state['server'] == 1 else "READY"
        b_col = THEME["busy"] if state['server'] == 1 else THEME["success"]
        self.stat_labels["STATUS BARISTA"].config(text=b_txt, fg=b_col)
        
        utilization = 0.0
        if current_clock > 0:
            utilization = state['area_b'] / current_clock
        self.stat_labels["UTILITAS SERVER"].config(text=f"{utilization:.2%}")

        self.stat_labels["TOTAL DILAYANI"].config(text=str(self.engine.served_count))
        self.stat_labels["AREA UNDER Q(t)"].config(text=f"{state['area_q']:.2f}")
        self.stat_labels["AREA UNDER B(t)"].config(text=f"{state['area_b']:.2f}")
        
        dn = state['last_dn']
        self.stat_labels["DELAY TIME d(n)"].config(text=f"{dn:.2f}")
        
        lq = 0.0
        if current_clock > 0:
            lq = state['area_q'] / current_clock
        self.stat_labels["RATA ANTRIAN Q(n)"].config(text=f"{lq:.2f}")

    def reset_stats(self):
        for k, v in self.stat_labels.items():
            val = "0"
            if "JAM" in k or "DELAY" in k or "RATA" in k: val = "0.00"
            if "AREA" in k: val = "0.00"
            if "%" in k: val = "0.00%"
            v.config(text=val, fg="white")

    def draw_welcome(self):
        self.canvas.delete("all")
        self.canvas.create_text(400, 220, text="MIDDLE SQUARE", font=("Montserrat", 24, "bold"), fill="#BCAAA4")
        self.canvas.create_text(400, 260, text="Time-Seeded (Auto)", font=("Segoe UI", 12), fill="#D7CCC8")

    def draw_cafe_scene(self, state=None, initial=False):
        self.canvas.delete("all")
        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 100: W = 800

        floor_y = H - 120
        self.canvas.create_rectangle(0, floor_y, W, H, fill=THEME["floor"], outline="")
        
        # --- WORKSTATION ---
        desk_x_start = 180
        desk_x_end = 280
        desk_height = 80
        
        self.canvas.create_rectangle(desk_x_start+10, floor_y, desk_x_start+20, floor_y+desk_height, fill="#5D4037", outline="")
        self.canvas.create_rectangle(desk_x_end-20, floor_y, desk_x_end-10, floor_y+desk_height, fill="#5D4037", outline="")
        self.canvas.create_rectangle(desk_x_start, floor_y-10, desk_x_end, floor_y+60, fill="#795548", outline="")
        self.canvas.create_rectangle(desk_x_start-10, floor_y-20, desk_x_end+10, floor_y-10, fill="#3E2723", outline="")
        self.canvas.create_text((desk_x_start+desk_x_end)/2, floor_y+20, text="PICK UP", font=("Arial", 9, "bold"), fill="#D7CCC8")

        machine_x = 80
        self.canvas.create_rectangle(machine_x, floor_y-100, machine_x+70, floor_y, fill="#BDBDBD", outline="black")
        self.canvas.create_text(machine_x+35, floor_y-80, text="ESPRESSO", font=("Arial", 6), fill="red")

        barista_x = 130 
        barista_y = floor_y - 30
        barista_icon = "👨‍🍳"
        if state and state['server'] == 1:
            barista_icon = "👨‍🍳♨️"
        
        self.canvas.create_text(barista_x, barista_y, text=barista_icon, font=("Arial", 50))
        self.canvas.create_text(barista_x, floor_y+20, text="BARISTA", font=("Segoe UI", 10, "bold"), fill=THEME["text_dark"])

        # --- SERVICE AREA ---
        service_spot_x = 350
        if state and state['server'] == 1:
            current_cust = state['served_id'] if state['served_id'] else "?"
            self.canvas.create_text(service_spot_x, floor_y-20, text="🧍", font=("Arial", 50), fill=THEME["text_dark"])
            self.canvas.create_text(service_spot_x, floor_y-70, text=f"Order #{current_cust}", font=("Consolas", 10, "bold"), fill="black")
            self.canvas.create_line(desk_x_end+10, floor_y-20, service_spot_x-20, floor_y-20, fill=THEME["primary"], dash=(2,2))

        # --- QUEUE AREA ---
        queue_start_x = 450
        person_spacing = 70
        q_len = state['q_len'] if state else 0
        
        if q_len > 0:
            self.canvas.create_text(queue_start_x, floor_y-90, text="WAITING LINE", font=("Segoe UI", 10, "bold", "italic"), anchor="w", fill="#757575")

        for i in range(q_len):
            current_x = queue_start_x + (i * person_spacing)
            if current_x > W - 50:
                self.canvas.create_text(W-30, floor_y-20, text=f"+{q_len-i}", font=("Arial", 14, "bold"))
                break
            
            self.canvas.create_text(current_x, floor_y-20, text="🧍", font=("Arial", 45), fill="#5D4037")
            self.canvas.create_text(current_x+15, floor_y-55, text="💭", font=("Arial", 12))

if __name__ == "__main__":
    root = tk.Tk()
    app = CafeSimulationApp(root)
    root.mainloop()