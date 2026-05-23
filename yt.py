import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import module

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None


current_download_thread = None

root = tk.Tk()
root.title("YouTube Downloader")
root.geometry("1040x820")
root.minsize(920, 700)
root.configure(bg="#0f172a")

COLORS = {
    "bg": "#0f172a",
    "surface": "#111827",
    "surface_alt": "#1f2937",
    "border": "#334155",
    "text": "#e5e7eb",
    "muted": "#94a3b8",
    "accent": "#38bdf8",
    "accent_dark": "#0284c7",
    "success": "#22c55e",
    "warning": "#f59e0b",
    "danger": "#ef4444",
    "input": "#020617",
}

FONT = "Segoe UI"

style = ttk.Style()
try:
    style.theme_use("clam")
except tk.TclError:
    pass

style.configure(
    "Modern.TButton",
    font=(FONT, 10, "bold"),
    padding=(14, 9),
    borderwidth=0,
    relief="flat",
    foreground=COLORS["text"],
    background=COLORS["surface_alt"],
)
style.map(
    "Modern.TButton",
    background=[("active", "#334155"), ("pressed", "#475569"), ("disabled", "#1e293b")],
    foreground=[("disabled", "#64748b")],
)
style.configure(
    "Modern.Horizontal.TProgressbar",
    troughcolor=COLORS["surface_alt"],
    background=COLORS["accent"],
    bordercolor=COLORS["surface_alt"],
    lightcolor=COLORS["accent"],
    darkcolor=COLORS["accent"],
)
style.configure(
    "Modern.TCombobox",
    fieldbackground=COLORS["input"],
    background=COLORS["surface_alt"],
    foreground=COLORS["text"],
    arrowcolor=COLORS["accent"],
    bordercolor=COLORS["border"],
    lightcolor=COLORS["border"],
    darkcolor=COLORS["border"],
    padding=8,
)
style.map(
    "Modern.TCombobox",
    fieldbackground=[("readonly", COLORS["input"])],
    foreground=[("readonly", COLORS["text"])],
)
style.configure(
    "Modern.Horizontal.TScale",
    background=COLORS["surface"],
    troughcolor=COLORS["surface_alt"],
    bordercolor=COLORS["border"],
    lightcolor=COLORS["accent"],
    darkcolor=COLORS["accent"],
)


def icon(codepoint, fallback=""):
    return chr(codepoint) if codepoint else fallback


def section(parent, **pack_options):
    frame = tk.Frame(
        parent,
        bg=COLORS["surface"],
        highlightbackground=COLORS["border"],
        highlightcolor=COLORS["border"],
        highlightthickness=1,
        bd=0,
    )
    frame.pack(**pack_options)
    return frame


def label(parent, text, size=10, weight="normal", fg=None, bg=None, **kwargs):
    return tk.Label(
        parent,
        text=text,
        bg=bg or COLORS["surface"],
        fg=fg or COLORS["text"],
        font=(FONT, size, weight),
        **kwargs,
    )


def load_app_logo(size=44):
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "yt-6273367_1280.png")
    if not os.path.exists(logo_path):
        return None

    if Image and ImageTk:
        try:
            img = Image.open(logo_path).convert("RGBA")
            img.thumbnail((size, size), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            pass

    try:
        return tk.PhotoImage(file=logo_path)
    except tk.TclError:
        return None


def safe_ui(callback, *args):
    root.after(0, lambda: callback(*args))


def append_status(text):
    status_text_area.insert(tk.END, text)
    status_text_area.see(tk.END)


def update_progress(current, total, status_text=""):
    try:
        progress = (current / total) * 100 if total > 0 else 0
        progress_bar["value"] = progress
        progress_label.config(text=f"Progress: {current}/{total} ({progress:.1f}%) {status_text}")
        root.update_idletasks()
    except Exception as e:
        print(f"Error updating progress: {e}")


def set_downloading_state(is_downloading):
    download_button.config(state=tk.DISABLED if is_downloading else tk.NORMAL)
    cancel_button.config(state=tk.NORMAL if is_downloading else tk.DISABLED)


def handle_download_result(result):
    result_msg = result["result_msg"]
    batch_folder = result["batch_folder"]
    failed_urls = result["failed_urls"]

    if result["successful_downloads"] > 0:
        msg = f"{result_msg}\n\nVideo disimpan di:\n{batch_folder}"
        if failed_urls:
            msg += f"\n\n{len(failed_urls)} URL gagal diunduh.\nCek file 'failed_urls.txt' untuk mencoba ulang."
        messagebox.showinfo("Selesai", msg)
    elif result["cancelled"]:
        messagebox.showwarning("Dibatalkan", f"{result_msg}\n\nVideo yang berhasil disimpan di:\n{batch_folder}")
    else:
        messagebox.showerror(
            "Gagal",
            "Semua download gagal!\n\nPeriksa:\n"
            "- Koneksi internet\n"
            "- File log untuk detail error\n"
            "- File 'failed_urls.txt' untuk retry\n\n"
            f"Log: {result['log_path']}",
        )


def bulk_clean_urls():
    content = get_url_text()
    if not content:
        messagebox.showinfo("Info", "Tidak ada URL untuk dibersihkan.")
        return

    cleaned, total_lines = module.clean_urls(content)
    url_text_area.delete(1.0, tk.END)
    url_text_area.insert(1.0, "\n".join(cleaned))
    url_text_area.config(fg=COLORS["text"])
    set_url_placeholder_active(False)
    update_url_counter()
    messagebox.showinfo("Selesai", f"Berhasil dibersihkan!\nTotal: {total_lines} -> {len(cleaned)} URL unik.")


def download_clips():
    global current_download_thread

    url_text = get_url_text()
    if not url_text:
        messagebox.showerror("Error", "Masukkan minimal 1 URL YouTube!")
        return

    raw_urls = [url.strip() for url in url_text.split("\n") if url.strip()]
    if len(raw_urls) > 1000:
        messagebox.showerror("Error", f"Maksimal 1000 URL! Anda memasukkan {len(raw_urls)} URL.")
        return

    valid_urls, invalid_urls = module.validate_urls(raw_urls)
    if not valid_urls:
        messagebox.showerror("Error", "Tidak ada URL YouTube valid yang ditemukan!")
        return

    if invalid_urls:
        invalid_count = len(invalid_urls)
        if not messagebox.askyesno(
            "Peringatan",
            f"Ditemukan {invalid_count} URL tidak valid yang akan diabaikan.\n"
            f"Melanjutkan dengan {len(valid_urls)} URL valid?\n\n"
            "URL tidak valid akan disimpan ke file log.",
        ):
            return

    output_folder = filedialog.askdirectory(title="Pilih Folder Penyimpanan")
    if not output_folder:
        messagebox.showerror("Error", "Pilih folder penyimpanan!")
        return

    resolution = resolution_var.get()
    crf = crf_var.get()
    progress_bar["value"] = 0
    progress_label.config(text="Memulai bulk download...")
    status_text_area.delete(1.0, tk.END)
    set_downloading_state(True)

    def progress_callback(current, total, status_text=""):
        safe_ui(update_progress, current, total, status_text)

    def status_callback(text):
        safe_ui(append_status, text)

    def cancel_check():
        return getattr(threading.current_thread(), "cancelled", False)

    def run_download():
        try:
            result = module.download_batch(
                valid_urls=valid_urls,
                invalid_urls=invalid_urls,
                output_folder=output_folder,
                resolution=resolution,
                crf=crf,
                progress_callback=progress_callback,
                status_callback=status_callback,
                cancel_check=cancel_check,
            )
            safe_ui(handle_download_result, result)
        except Exception as e:
            status_callback(f"ERR Terjadi kesalahan sistem: {e}\n")
            safe_ui(messagebox.showerror, "Error", f"Terjadi kesalahan sistem: {e}")
        finally:
            safe_ui(set_downloading_state, False)

    current_download_thread = threading.Thread(target=run_download, daemon=True)
    current_download_thread.start()


def cancel_download():
    global current_download_thread
    if current_download_thread and current_download_thread.is_alive():
        current_download_thread.cancelled = True
        cancel_button.config(state=tk.DISABLED)
        append_status("\nMembatalkan download...\n")


def clear_urls():
    url_text_area.delete(1.0, tk.END)
    show_url_placeholder()


def load_urls_from_file():
    file_path = filedialog.askopenfilename(
        title="Pilih file berisi URLs",
        filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
    )
    if not file_path:
        return

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        lines = []
        for line in content.split("\n"):
            line = line.strip()
            if line and not line.startswith("#"):
                lines.append(line)

        url_text_area.delete(1.0, tk.END)
        url_text_area.insert(1.0, "\n".join(lines))
        url_text_area.config(fg=COLORS["text"])
        set_url_placeholder_active(False)

        bulk_clean_urls()

        valid_urls, invalid_urls = module.validate_urls(lines)
        msg = f"Berhasil memuat {len(lines)} baris dari file.\n"
        msg += f"Valid (setelah dibersihkan): {len(valid_urls)} URLs\n"
        if invalid_urls:
            msg += f"Tidak valid: {len(invalid_urls)} URLs"
        messagebox.showinfo("Berhasil", msg)
    except Exception as e:
        messagebox.showerror("Error", f"Gagal membaca file: {e}")


# App shell
app_frame = tk.Frame(root, bg=COLORS["bg"])
app_frame.pack(fill=tk.BOTH, expand=True, padx=18, pady=14)

# Header
hero_frame = tk.Frame(app_frame, bg=COLORS["bg"])
hero_frame.pack(fill=tk.X, pady=(0, 8))

title_stack = tk.Frame(hero_frame, bg=COLORS["bg"])
title_stack.pack(side=tk.LEFT, fill=tk.X, expand=True)

title_row = tk.Frame(title_stack, bg=COLORS["bg"])
title_row.pack(anchor="w")

app_logo = load_app_logo(46)
if app_logo:
    root.iconphoto(True, app_logo)
    tk.Label(title_row, image=app_logo, bg=COLORS["bg"], bd=0).pack(side=tk.LEFT, padx=(0, 12))

tk.Label(
    title_row,
    text="YouTube Downloader",
    bg=COLORS["bg"],
    fg=COLORS["text"],
    font=(FONT, 20, "bold"),
).pack(side=tk.LEFT)

tk.Label(
    title_stack,
    text="Cleaner, smart format fallback, remux MP4, dan kompresi FFmpeg dalam satu workspace.",
    bg=COLORS["bg"],
    fg=COLORS["muted"],
    font=(FONT, 9),
).pack(anchor="w", pady=(4, 0))

version_pill = tk.Label(
    hero_frame,
    text="v3.0",
    bg=COLORS["surface_alt"],
    fg=COLORS["accent"],
    font=(FONT, 10, "bold"),
    padx=14,
    pady=7,
)
version_pill.pack(side=tk.RIGHT)

# Main two-column layout
main_frame = tk.Frame(app_frame, bg=COLORS["bg"])
main_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

right_frame = tk.Frame(main_frame, bg=COLORS["bg"], width=340)
right_frame.pack(side=tk.RIGHT, fill=tk.BOTH)
right_frame.pack_propagate(False)

left_frame = tk.Frame(main_frame, bg=COLORS["bg"])
left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 12))

# URL panel
url_panel = section(left_frame, pady=(0, 10), fill=tk.BOTH, expand=True)
url_panel.grid_columnconfigure(0, weight=1)
url_panel.grid_rowconfigure(1, weight=1)

url_header_frame = tk.Frame(url_panel, bg=COLORS["surface"])
url_header_frame.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))
url_header_frame.grid_columnconfigure(0, weight=1)

label(url_header_frame, text="Daftar URL YouTube", size=13, weight="bold").grid(row=0, column=0, sticky="w")
label(url_header_frame, text="Satu URL per baris, maksimal 1000 URL.", size=9, fg=COLORS["muted"]).grid(
    row=1,
    column=0,
    sticky="w",
    pady=(2, 0),
)

url_buttons_frame = tk.Frame(url_header_frame, bg=COLORS["surface"])
url_buttons_frame.grid(row=0, column=1, rowspan=2, sticky="e")
ttk.Button(url_buttons_frame, text=f"{icon(0x1f4c1)} Muat File", command=load_urls_from_file, style="Modern.TButton").pack(
    side=tk.LEFT,
    padx=(0, 8),
)
ttk.Button(url_buttons_frame, text=f"{icon(0x232b)} Kosongkan", command=clear_urls, style="Modern.TButton").pack(
    side=tk.LEFT,
    padx=(0, 8),
)
ttk.Button(url_buttons_frame, text=f"{icon(0x2728)} Bersihkan URL", command=bulk_clean_urls, style="Modern.TButton").pack(
    side=tk.LEFT
)

url_frame = tk.Frame(url_panel, bg=COLORS["surface"])
url_frame.grid(row=1, column=0, sticky="nsew", padx=18)
url_text_area = scrolledtext.ScrolledText(
    url_frame,
    height=12,
    width=100,
    font=(FONT, 10),
    wrap=tk.WORD,
    bg=COLORS["input"],
    fg=COLORS["text"],
    insertbackground=COLORS["accent"],
    selectbackground="#164e63",
    selectforeground="#ffffff",
    relief=tk.FLAT,
    borderwidth=0,
    padx=14,
    pady=12,
)
url_text_area.pack(fill=tk.BOTH, expand=True)

url_placeholder_text = """Paste URLs YouTube di sini (satu per baris)...

Contoh:
https://www.youtube.com/watch?v=dQw4w9WgXcQ
https://www.youtube.com/watch?v=9bZkp7q19f0
https://youtube.com/shorts/LDrEvE1M_fs?si=LIj3jqgcxWCJUOJc
https://youtu.be/kJQP7kiw5Fk"""
url_placeholder_active = False


def set_url_placeholder_active(value):
    global url_placeholder_active
    url_placeholder_active = value


def show_url_placeholder():
    set_url_placeholder_active(True)
    url_text_area.delete(1.0, tk.END)
    url_text_area.insert(1.0, url_placeholder_text)
    url_text_area.config(fg=COLORS["muted"])
    update_url_counter()


def hide_url_placeholder(*args):
    if url_placeholder_active:
        set_url_placeholder_active(False)
        url_text_area.delete(1.0, tk.END)
        url_text_area.config(fg=COLORS["text"])


def restore_url_placeholder(*args):
    if not url_text_area.get(1.0, tk.END).strip():
        show_url_placeholder()


def get_url_text():
    if url_placeholder_active:
        return ""
    return url_text_area.get(1.0, tk.END).strip()


counter_frame = tk.Frame(url_panel, bg=COLORS["surface"])
counter_frame.grid(row=2, column=0, sticky="ew", padx=18, pady=(6, 10))
url_counter_label = label(counter_frame, text="URLs: 0", size=10, fg=COLORS["muted"])
url_counter_label.pack(side=tk.LEFT)


def update_url_counter(*args):
    try:
        content = get_url_text()
        raw_urls = [url.strip() for url in content.split("\n") if url.strip()]
        valid_urls, invalid_urls = module.validate_urls(raw_urls)

        valid_count = len(valid_urls)
        invalid_count = len(invalid_urls)
        total_count = valid_count + invalid_count

        if total_count == 0:
            url_counter_label.config(text="URLs: 0", fg=COLORS["muted"])
        elif invalid_count > 0:
            color = COLORS["warning"] if total_count <= 1000 else COLORS["danger"]
            url_counter_label.config(text=f"URLs: {valid_count} valid, {invalid_count} invalid ({total_count}/1000)", fg=color)
        else:
            color = COLORS["success"] if total_count <= 1000 else COLORS["danger"]
            url_counter_label.config(text=f"URLs: {valid_count}/1000", fg=color)
    except Exception:
        url_counter_label.config(text="URLs: Error", fg=COLORS["danger"])


url_text_area.bind("<FocusIn>", hide_url_placeholder)
url_text_area.bind("<FocusOut>", restore_url_placeholder)
url_text_area.bind("<KeyRelease>", update_url_counter)
url_text_area.bind("<ButtonRelease>", update_url_counter)
show_url_placeholder()

# Settings
settings_panel = section(left_frame, pady=(0, 10), fill=tk.X)
settings_frame = tk.Frame(settings_panel, bg=COLORS["surface"])
settings_frame.pack(fill=tk.X, padx=18, pady=8)
settings_frame.grid_columnconfigure(5, weight=1)

label(settings_frame, text=f"{icon(0x1f3ac)} Resolusi", size=10, weight="bold").grid(
    row=0,
    column=0,
    padx=(0, 8),
    pady=5,
    sticky="w",
)
resolution_var = tk.StringVar(value="1080")
resolutions = ["144", "240", "360", "480", "720", "1080", "1440", "2160"]
resolution_dropdown = ttk.Combobox(
    settings_frame,
    textvariable=resolution_var,
    values=resolutions,
    state="readonly",
    width=10,
    style="Modern.TCombobox",
)
resolution_dropdown.grid(row=0, column=1, padx=(0, 16), pady=5)

label(settings_frame, text=f"{icon(0x2699)} CRF", size=10, weight="bold").grid(
    row=0,
    column=2,
    padx=(0, 8),
    pady=5,
    sticky="w",
)
crf_var = tk.IntVar(value=28)
crf_slider = ttk.Scale(
    settings_frame,
    from_=18,
    to=35,
    orient="horizontal",
    variable=crf_var,
    length=130,
    style="Modern.Horizontal.TScale",
)
crf_slider.grid(row=0, column=3, padx=(0, 12), pady=5)

crf_label = label(settings_frame, text="CRF: 28", size=10, weight="bold", fg=COLORS["accent"])
crf_label.grid(row=0, column=4, padx=(0, 6), pady=5)


def update_crf_label(*args):
    crf_label.config(text=f"CRF: {crf_var.get()}")


crf_var.trace("w", update_crf_label)

label(settings_frame, text="18 = kualitas tinggi, 35 = ukuran lebih kecil.", size=8, fg=COLORS["muted"]).grid(
    row=1,
    column=0,
    columnspan=6,
    pady=(0, 0),
    sticky="w",
)

# Progress
progress_panel = section(left_frame, pady=(0, 10), fill=tk.X)
progress_frame = tk.Frame(progress_panel, bg=COLORS["surface"])
progress_frame.pack(fill=tk.X, padx=18, pady=8)
progress_label = label(progress_frame, text="Siap untuk download", size=10, fg=COLORS["muted"])
progress_label.pack(anchor="w", pady=(0, 8))
progress_bar = ttk.Progressbar(progress_frame, mode="determinate", length=600, style="Modern.Horizontal.TProgressbar")
progress_bar.pack(fill=tk.X)

# Controls
button_frame = tk.Frame(left_frame, bg=COLORS["bg"])
button_frame.pack(fill=tk.X, pady=(0, 10))
button_frame.grid_columnconfigure(0, weight=1)
button_inner = tk.Frame(button_frame, bg=COLORS["bg"])
button_inner.grid(row=0, column=0)

download_button = tk.Button(
    button_inner,
    text=f"{icon(0x25b6)} Mulai Bulk Download & Kompres",
    command=download_clips,
    bg=COLORS["accent_dark"],
    fg="#ffffff",
    activebackground="#0369a1",
    activeforeground="#ffffff",
    disabledforeground="#94a3b8",
    font=(FONT, 11, "bold"),
    padx=22,
    pady=10,
    relief=tk.FLAT,
    bd=0,
    cursor="hand2",
)
download_button.pack(side=tk.LEFT, padx=(0, 10))

cancel_button = tk.Button(
    button_inner,
    text=f"{icon(0x23f9)} Batalkan",
    command=cancel_download,
    state=tk.DISABLED,
    bg=COLORS["danger"],
    fg="#ffffff",
    activebackground="#dc2626",
    activeforeground="#ffffff",
    disabledforeground="#94a3b8",
    font=(FONT, 11, "bold"),
    padx=22,
    pady=10,
    relief=tk.FLAT,
    bd=0,
    cursor="hand2",
)
cancel_button.pack(side=tk.LEFT)

# Status
status_panel = section(right_frame, fill=tk.BOTH, expand=True)
status_panel.grid_columnconfigure(0, weight=1)
status_panel.grid_rowconfigure(1, weight=1)
label(status_panel, text="Status Download", size=13, weight="bold").grid(row=0, column=0, sticky="w", padx=16, pady=(16, 8))
status_frame = tk.Frame(status_panel, bg=COLORS["surface"])
status_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
status_text_area = scrolledtext.ScrolledText(
    status_frame,
    height=5,
    width=100,
    font=("Consolas", 9),
    wrap=tk.WORD,
    bg=COLORS["input"],
    fg=COLORS["text"],
    insertbackground=COLORS["accent"],
    selectbackground="#164e63",
    selectforeground="#ffffff",
    relief=tk.FLAT,
    borderwidth=0,
    padx=14,
    pady=12,
)
status_text_area.pack(fill=tk.BOTH, expand=True)
status_text_area.insert(tk.END, "Log status download akan muncul di sini.\n")

# Footer
instructions = tk.Label(
    app_frame,
    text=(
        f"{icon(0x2139)} Paste URLs YouTube atau muat dari file, klik Bersihkan URL, atur resolusi & CRF, lalu klik download. "
        "Video disimpan dalam folder bertimestamp. URL gagal dikumpulkan dalam failed_urls.txt untuk retry."
    ),
    bg=COLORS["bg"],
    fg=COLORS["muted"],
    font=(FONT, 9),
    wraplength=920,
)
instructions.pack(pady=(0, 4))

version_label = tk.Label(
    app_frame,
    text="Shorts Normalizer + Smart Format Fallback + FFmpeg Remux/Compress",
    bg=COLORS["bg"],
    font=(FONT, 8),
    fg=COLORS["muted"],
)
version_label.pack(pady=(0, 2))


if __name__ == "__main__":
    root.mainloop()
