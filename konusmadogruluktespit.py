# -*- coding: utf-8 -*-
# FULL INTEGRATED A-VERSION — PART 1 (Imports + Utils + Video/Mic Panels)


import os, locale
for var in ("LC_ALL", "LC_TIME", "LANG", "LANGUAGE"):
    os.environ.pop(var, None)

try:
    locale.setlocale(locale.LC_ALL, "")
except locale.Error:
    locale.setlocale(locale.LC_ALL, "C")

# ---------------------------------------------------------
# MODULE IMPORTS
# ---------------------------------------------------------
import tkinter as tk
from tkinter import filedialog, messagebox, Text

from ttkbootstrap import Style
from ttkbootstrap.widgets import Frame, Button, Label, Entry, Progressbar
from ttkbootstrap.widgets import Combobox, Radiobutton, Checkbutton

import yt_dlp
import whisper
import sounddevice as sd
from scipy.io.wavfile import write

import subprocess, tempfile, uuid, datetime, threading, json, re
from urllib.parse import urlparse

# ---------------------------------------------------------
# OPENAI CLIENT
# ---------------------------------------------------------
from openai import OpenAI

client = OpenAI(
    api_key=""
)

# ---------------------------------------------------------
# DIRECTORIES
# ---------------------------------------------------------
BASE_DIR = os.getcwd()
DATA_DIR = os.path.join(BASE_DIR, "data")
TEXT_DIR = os.path.join(DATA_DIR, "texts")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
os.makedirs(TEXT_DIR, exist_ok=True)

FFMPEG_EXE = r"C:\ffmpeg\bin\ffmpeg.exe"

# ---------------------------------------------------------
# STATE FUNCTIONS
# ---------------------------------------------------------
def load_state():
    if not os.path.exists(STATE_FILE):
        return {"link_count": 0}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"link_count": 0}

def save_state(state: dict):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

STATE = load_state()
def increment_link_count(n=1):
    STATE["link_count"] = STATE.get("link_count", 0) + n
    save_state(STATE)
# ---------------------------------------------------------
# UTILS
# ---------------------------------------------------------
def is_valid_url(url: str):
    try:
        r = urlparse(url)
        return all([r.scheme, r.netloc])
    except:
        return False

def new_sid():
    return uuid.uuid4().hex[:8]

def now_tag():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

def save_text(kind, sid, header, text, analysis):
    fn = f"{now_tag()}_{kind}_{sid}.txt"
    p = os.path.join(TEXT_DIR, fn)
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"=== Kaynak: {header}\n")
        f.write(f"=== Tür: {kind}\n")
        f.write(f"=== Oturum: {sid}\n")
        f.write(f"=== Zaman: {datetime.datetime.now()}\n\n")
        f.write(">>> Metin / Döküm:\n" + text.strip() + "\n\n")
        f.write(">>> Doğruluk Analizi:\n" + analysis.strip() + "\n")
    return p

# ---------------------------------------------------------
# YOUTUBE → WAV
# ---------------------------------------------------------
def download_youtube_audio(url):
    temp_dir = tempfile.gettempdir()
    output = os.path.join(temp_dir, "%(id)s.%(ext)s")

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": output,
        "prefer_ffmpeg": True,
        "ffmpeg_location": os.path.dirname(FFMPEG_EXE),
        "http_headers": {"User-Agent": "Mozilla/5.0"},
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}]
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return os.path.join(temp_dir, f"{info['id']}.wav")

# ---------------------------------------------------------
# FACT-CHECK ENGINE
# ---------------------------------------------------------
def fact_check_claims(text):
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]

    # -------------------------------
    # Yardımcı kurallar
    # -------------------------------
    def is_clickbait(s):
        return bool(re.search(
            r"(şaşır|inanamayacaksın|duyunca|şok|bilmediğin|inanılmaz)",
            s.lower()
        ))

    def is_dependent(s):
        return bool(re.match(
            r"(bu |şu |o |bu sayede|üstelik|ancak|böylece|ağızlarının)",
            s.lower()
        ))

    sentences = []
    for s in raw_sentences:
        if re.fullmatch(r"\d+\.", s):
            continue
        if len(s.split()) < 3:
            continue
        sentences.append(s)

    results = []

    i = 0
    while i < len(sentences):
        s = sentences[i]

        # 1️⃣ Clickbait → analiz dışı
        if is_clickbait(s):
            results.append(
                f"🗣 {s}\n➡ ⚠️ Giriş / yorum cümlesi – doğruluk analizi yapılmadı.\n"
            )
            i += 1
            continue

        # 2️⃣ Bağımlı cümle → öncekiyle birleştir
        if is_dependent(s) and i > 0:
            s_to_check = sentences[i - 1] + " " + s
        else:
            s_to_check = s

        # 3️⃣ Bağlam sadece GEREKİRSE
        context = " ".join(sentences[max(0, i-2):i])

        needs_context = bool(
            re.search(r"\b(bu|şu|o|kese|bunlar|onlar|yağ|bunu|bunda)\b", s.lower())
        )

        prompt = f"""
Aşağıda bir metinden alınmış bir ifade bulunmaktadır.

İncelenen ifade:
"{s_to_check}"

Bağlam (yalnızca gerekirse kullan):
"{context}"

Görev:
1. İfadeyi önce TEK BAŞINA değerlendir.
2. Eğer ifade kendi içinde açık ve genel bilgi niteliğindeyse bağlamı kullanma.
3. Eğer ifade önceki cümlenin devamıysa, onu tek bir bütün olarak değerlendir.
4. Zamir veya gönderme varsa ({'VAR' if needs_context else 'YOK'}), yalnızca o durumda bağlamdan yararlan.
5. Bağlam uyumsuz diye otomatik olarak "emin değilim" deme.
6. Eğer ifade bir TARİH, YIL veya SAYISAL bilgi içeriyorsa:
   - Sadece kesin olarak doğru olduğundan emin isen "✅ Doğru" de.
   - En ufak bir şüphe varsa "❔ Emin değilim" veya "❌ Hatalı" kullan.
   - Tahmine, genel kanıya veya yaklaşık bilgiye dayanarak "Doğru" deme.
7. Üniversite kuruluş tarihi, resmî tarih ve sayısal bilgilerde resmî ve yaygın kabul gören bilgileri esas al.


Çıktı:
- ✅ Doğru
- ❌ Hatalı. Doğrusu: ...
- ❔ Emin değilim. Açıklama: ...
"""

        try:
            r = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "Sadece doğruluk analizi yap."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0
            )
            ans = r.choices[0].message.content.strip()
            results.append(f"🗣 {s}\n➡ {ans}\n")

        except Exception as e:
            results.append(f"🗣 {s}\n❌ Hata: {e}\n")

        i += 1

    return "\n".join(results)



# ---------------------------------------------------------
# BASE PANEL CLASS
# ---------------------------------------------------------
class BasePanel(Frame):
    def __init__(self, master):
        super().__init__(master, padding=20)

# ---------------------------------------------------------
# VIDEO PANEL
# ---------------------------------------------------------
class VideoPanel(BasePanel):
    def __init__(self, master, update_counter):
        super().__init__(master)
        self.update_counter = update_counter

        # SETTINGS
        self.segment_time = int(STATE.get("segment_time", 15))
        self.whisper_model_name = STATE.get("whisper_model", "medium")
        self.save_txt = STATE.get("save_txt", True)
        self.analysis_mode = STATE.get("analysis_mode", "hızlı")

        PANEL_BG = "#121212"

        # ================================
        # SAĞ ÜST KISIM
        # ================================
        top_right_frame = tk.Frame(self, bg=PANEL_BG)
        top_right_frame.pack(anchor="ne", padx=10, pady=5)

        self.counter_label_top = tk.Label(
            top_right_frame,
            text=f"🔗 Toplam analiz edilen link: {STATE.get('link_count', 0)}",
            font=("Segoe UI", 11, "bold"),
            bg=PANEL_BG,
            fg="white"
        )
        self.counter_label_top.pack(anchor="e")

        self.playlist_url = ""
        self.playlist_label = tk.Label(
            top_right_frame,
            text="📺 Playlist",
            font=("Segoe UI", 10, "underline"),
            fg="white",
            bg=PANEL_BG,
            cursor="hand2"
        )
        self.playlist_label.pack(anchor="e", pady=(4, 0))
        self.playlist_label.bind("<Button-1>", lambda e: os.system(f'start {self.playlist_url}'))

        # ================================
        # BAŞLIK
        # ================================
        tk.Label(
            self,
            text="🎬 Video Dosyası veya YouTube Bağlantısı",
            font=("Segoe UI", 15, "bold"),
            bg=PANEL_BG,
            fg="white"
        ).pack(pady=(20, 10))

        # ================================
        # LİNK GİRİŞİ
        # ================================
        self.entry = tk.Entry(self, width=70)
        self.entry.pack(pady=5)

        Button(
            self,
            text="🎧 Metne Çevir ve Analiz Et",
            width=30,
            command=self.start
        ).pack(pady=10)

        tk.Entry(self, width=80, state="disabled").pack(pady=10)

        self.progress = Progressbar(self, length=400)
        self.progress.pack(pady=10)

        self.output = Text(
            self,
            height=20,
            bg="#1C2833",
            fg="white",
            font=("Consolas", 10)
        )
        self.output.pack(fill="both", expand=True)

        # WHISPER yükleniyor
        self.whisper_model = whisper.load_model(self.whisper_model_name)
        self.write(f"📌 Whisper modeli yüklendi: {self.whisper_model_name}\n")
        self.write(f"📌 Segment süresi: {self.segment_time} saniye\n")

    # ==========================================
    # GEREKLİ → write()
    # ==========================================
    def write(self, msg):
        self.output.insert(tk.END, msg)
        self.output.see(tk.END)

    # ==========================================
    # START → THREAD
    # ==========================================
    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        self.progress.start()
    def refresh_counter(self):
        
        self.counter_label_top.config(
            
            text=f"🔗 Toplam analiz edilen link: {STATE.get('link_count', 0)}"
    )
        self.counter_label_top.update_idletasks()

    # ==========================================
    # EKSİK OLAN → run() — ARTIK EKLENDİ
    # ==========================================
    def run(self):
        try:
            self.output.delete("1.0", tk.END)

            path = self.entry.get().strip()

            # URL mi dosya mı?
            if path.startswith("http") and is_valid_url(path):
                self.write("🔗 YouTube indiriliyor...\n")
                wav = download_youtube_audio(path)
                kind = "url"
            elif os.path.isfile(path):
                wav = path
                kind = "file"
            else:
                self.write("❌ Hatalı bağlantı veya dosya yolu!\n")
                return

            self.write("🎧 Ses segmentlere ayrılıyor...\n")

            segdir = os.path.join(tempfile.gettempdir(), "seg_" + new_sid())
            os.makedirs(segdir, exist_ok=True)
            pattern = os.path.join(segdir, "part_%03d.wav")

            subprocess.call([
                FFMPEG_EXE, "-i", wav,
                "-f", "segment",
                "-segment_time", str(self.segment_time),
                "-ac", "1", "-ar", "16000",
                "-acodec", "pcm_s16le",
                pattern
            ])

            segments = sorted(os.path.join(segdir, f) for f in os.listdir(segdir))
            all_text, all_analysis = [], []

            for idx, s in enumerate(segments, 1):
                size = os.path.getsize(s)
                if size < 5000:
                    continue

                self.write(f"\n🔹 Parça {idx} ({size} byte)\n")

                result = self.whisper_model.transcribe(s, language="turkish", fp16=False)
                text = result.get("text", "").strip()
                self.write(f"🗣 {text}\n")

                if self.analysis_mode == "hızlı":
                    analysis = "⚡ Hızlı mod → temel doğruluk kontrolü.\n"
                else:
                    analysis = "🔎 Detaylı mod → geniş doğruluk analizi.\n"

                analysis += fact_check_claims(text)
                self.write(analysis)

                all_text.append(text)
                all_analysis.append(analysis)

            if self.save_txt:
                sid = new_sid()
                saved = save_text(kind, sid, path, "\n".join(all_text), "\n".join(all_analysis))
                self.write(f"\n📁 Kaydedildi: {saved}")

            STATE["link_count"] += 1
            save_state(STATE)
            self.after(0, lambda: (
            self.update_counter(),           # App içindeki sayaç
            self.refresh_counter()            # VideoPanel'deki sayaç
))

        except Exception as e:
            self.write(f"\n❌ Hata: {e}")

        finally:
            self.after(0, self.progress.stop)


# ---------------------------------------------------------
# MIC PANEL
# ---------------------------------------------------------


class MicPanel(BasePanel):
    def __init__(self, master):
        super().__init__(master)

        Label(self, text="🎤 Mikrofon Analizi",
              font=("Segoe UI", 13, "bold")).pack(pady=10)

        Button(self, text="🎙 10 Saniye Kayıt Al",
               width=30, command=self.start).pack(pady=10)

        self.progress = Progressbar(self, length=400)
        self.progress.pack(pady=10)

        self.output = Text(self, height=28, bg="#1C2833",
                           fg="white", font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)

        # Whisper HATA VEREN "base" DEĞİL → "small"
        self.mic_model = whisper.load_model("small")

    # EKSİK OLAN FONKSİYON (hatayı çözen)
    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        self.progress.start()

    def safe_write(self, msg):
        if self.winfo_exists():
            
           self.after(0, lambda: self.write(msg))

    def write(self, msg):
        self.output.insert(tk.END, msg)
        self.output.see(tk.END)
        

    def run(self):
        try:
            self.after(0, lambda: self.output.delete("1.0", tk.END))
            self.safe_write("🔴 Mikrofon kaydı başladı...\n")

            fs = 16000
            duration = 10
            audio = sd.rec(int(duration * fs), samplerate=fs, channels=1)
            sd.wait()

            import numpy as np
            if np.max(np.abs(audio)) != 0:
                audio = audio / np.max(np.abs(audio))

            temp = os.path.join(tempfile.gettempdir(),
                                f"mic_{new_sid()}.wav")
            write(temp, fs, audio)

            self.safe_write("🎤 Konuşma yazıya dönüyor...\n")

            result = self.mic_model.transcribe(temp, language="turkish")
            text = result.get("text", "").strip()

            self.safe_write(f"🗣 Konuşma: {text}\n\n")
            self.safe_write("🔍 Gerçeklik analizi yapılıyor...\n")

            analysis = fact_check_claims(text)
            self.safe_write(analysis)

            saved = save_text("mic", new_sid(), "MIC", text, analysis)
            self.safe_write(f"\n📁 Kaydedildi: {saved}")

        except Exception as e:
            self.safe_write(f"\n❌ Hata: {e}")
        finally:
           
            if self.winfo_exists():
              self.after(0, self.progress.stop)







# ---------------------------------------------------------
#      MANUEL METİN PANELİ
# ---------------------------------------------------------


class ManualPanel(BasePanel):
    def __init__(self, master):
        super().__init__(master)

        Label(self, text="✍️ Manuel Metin Analizi",
              font=("Segoe UI", 13, "bold")).pack(pady=10)

        self.textbox = Text(
            self, height=6,
            bg="#1C2833", fg="white",
            font=("Consolas", 10)
        )
        self.textbox.pack(fill="x", pady=10)
        
        Button(
            self, text="🔍 Analiz Et",
            width=25,
            command=self.start
        ).pack(pady=10)

        self.output = Text(
            self, height=18,
            bg="#1C2833", fg="white",
            font=("Consolas", 10)
        )
        self.output.pack(fill="both", expand=True)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        text = self.textbox.get("1.0", tk.END).strip()
        if not text:
            messagebox.showwarning("Boş", "Metin giriniz!")
            return

        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, "Analiz yapılıyor...\n")

        analysis = fact_check_claims(text)

        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, f"🗣 {text}\n\n{analysis}")

        saved = save_text("manual", new_sid(),
                          "MANUAL_INPUT", text, analysis)

        self.output.insert(tk.END, f"\n\n📁 Kaydedildi: {saved}\n")

# ---------------------------------------------------------
#      KAYITLAR PANELİ
# ---------------------------------------------------------
class RecordsPanel(BasePanel):
    def __init__(self, master):
        super().__init__(master)

        Label(self, text="📁 Tüm Kayıtlar",
              font=("Segoe UI", 13, "bold")).pack(pady=10)

        self.listbox = tk.Listbox(self, height=15,
                                  bg="#1C2833", fg="white",
                                  font=("Consolas", 10))
        self.listbox.pack(fill="x")

        Button(self, text="📄 Görüntüle",
               width=25, command=self.show_file).pack(pady=10)

        self.output = Text(self, height=15,
                           bg="#1C2833", fg="white",
                           font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)

        self.refresh()

    def refresh(self):
        self.listbox.delete(0, tk.END)
        for f in os.listdir(TEXT_DIR):
            self.listbox.insert(tk.END, f)

    def show_file(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        fname = self.listbox.get(sel[0])
        path = os.path.join(TEXT_DIR, fname)

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, content)


# ---------------------------------------------------------
#      AYARLAR PANELİ
# ---------------------------------------------------------



# ÖNEMLİ: tkinter.ttk KULLANILMIYOR

class SettingsPanel(BasePanel):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app

        Label(self, text="⚙️ Ayarlar",
              font=("Segoe UI", 16, "bold"),
              bootstyle="info").pack(anchor="w", pady=10)

        # ===========================
        # 1) SEGMENT SÜRESİ
        # ===========================
        Label(self, text="🎛 Segment Süresi (saniye):",
              font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 3))

        self.segment_var = tk.StringVar(value=STATE.get("segment_time", "15"))
        Combobox(
            self,
            textvariable=self.segment_var,
            values=["10", "15", "30"],
            width=10,
            state="readonly"
        ).pack(anchor="w", pady=2)  

        # ===========================
        # 2) WHISPER MODELİ
        # ===========================
        Label(self, text="🧠 Whisper Modeli:",
              font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 3))

        self.whisper_var = tk.StringVar(value=STATE.get("whisper_model", "medium"))
        Combobox(
            self,
            textvariable=self.whisper_var,
            values=["base", "small", "medium"],
            width=10,
            state="readonly"
        ).pack(anchor="w", pady=2)

        # ===========================
        # 3) TEMA
        # ===========================
        Label(self, text="🎨 Tema Seçimi:",
              font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 3))

        self.theme_var = tk.StringVar(value=STATE.get("theme", "superhero"))
        Combobox(
            self,
            textvariable=self.theme_var,
            values=["superhero", "darkly", "flatly", "solar", "cyborg", "morph"],
            width=12,
            state="readonly"
        ).pack(anchor="w", pady=2)

        # ===========================
        # YOĞUNLUK
        # ===========================
        Label(self, text="🔍 Analiz Yoğunluğu:",
              font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 3))

        self.analysis_var = tk.StringVar(value=STATE.get("analysis_mode", "hızlı"))

        Radiobutton(self, text="⚡ Hızlı",
                    variable=self.analysis_var, value="hızlı").pack(anchor="w")
        Radiobutton(self, text="🔎 Detaylı",
                    variable=self.analysis_var, value="detaylı").pack(anchor="w")

        # ===========================
        # TXT Kaydet
        # ===========================
        Label(self, text="💾 TXT Kaydet:",
              font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 3))

        self.save_txt_var = tk.BooleanVar(value=STATE.get("save_txt", True))
        Checkbutton(self, text="Dosyaları otomatik kaydet",
                    variable=self.save_txt_var).pack(anchor="w")

        # KAYDET
        Button(self,
               text="💾 Ayarları Kaydet",
               width=20,
               bootstyle="success",
               command=self.save_settings).pack(pady=25)

        # GERİ
        Button(self,
               text="← Geri",
               width=15,
               bootstyle="secondary-outline",
               command=self.go_back).pack()

    def save_settings(self):
        STATE["segment_time"] = self.segment_var.get()
        STATE["whisper_model"] = self.whisper_var.get()
        STATE["theme"] = self.theme_var.get()
        STATE["analysis_mode"] = self.analysis_var.get()
        STATE["save_txt"] = self.save_txt_var.get()
        save_state(STATE)
       
        self.app.apply_settings()
        messagebox.showinfo("Kaydedildi", "Ayarlar başarıyla kaydedildi!")  
    def go_back(self):
        self.app.show_video()


# =====================================================================
#                      PART–3  → ANA UYGULAMA (App Class)
# =====================================================================

class App(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("🎙 Konuşma Videolarında Doğruluk Tespiti Sistemi")
        self.geometry("1100x800")
        self.configure(bg="#121212")

        self.style = Style("superhero")

        # SOL MENÜ
        self.menu_items = [
            ("VIDEO", "🎬", self.show_video),
            ("MIC", "🎤", self.show_mic),
            ("MANUAL", "✍️", self.show_manual),
            ("RECORDS", "📁", self.show_records),
            ("SETTINGS", "⚙️", self.show_settings),
        ]

        
        self.menu_frame = Frame(self, padding=10, width=70)
        self.menu_frame.pack(side="left", fill="y")

        self.menu_frame.configure(bootstyle="dark")

        self.menu_buttons = {}

        for key, icon, cmd in self.menu_items:
            btn = Button(
                self.menu_frame,
                text=icon,
                width=4,
                bootstyle="secondary-outline",
                command=cmd
            )
            btn.pack(pady=15)
            self.menu_buttons[key] = btn

            btn.bind("<Enter>", lambda e, k=key, i=icon: self.expand_button(k, i))
            btn.bind("<Leave>", lambda e, k=key, i=icon: self.collapse_button(k, i))

        # ANA PANEL
        self.panel_frame = Frame(self, padding=10)
        self.panel_frame.pack(side="right", fill="both", expand=True)


        self.counter_label_top = Label(
            self.panel_frame,
            text=f"🔗 Toplam analiz edilen link: {STATE.get('link_count', 0)}",
            font=("Segoe UI", 11, "bold")
        )
        self.counter_label_top.place(x=700, y=5)

        # PANELLER
        self.video_panel   = VideoPanel(self.panel_frame, self.update_counter)
        self.mic_panel     = MicPanel(self.panel_frame)
        self.manual_panel  = ManualPanel(self.panel_frame)
        self.records_panel = RecordsPanel(self.panel_frame)
        self.settings_panel = SettingsPanel(self.panel_frame, self)

        self.current_panel = None
        self.show_video()

      #  apply_settings BURAYA GELECEK 
    def apply_settings(self):
       # ============================
       # 1) Tema değiştir
       # ============================
       try:
           new_theme = STATE.get("theme", "superhero")
           self.style.theme_use(new_theme)
       except:
           pass

       # ============================
       # 2) Video panel ayarlarını güncelle
       # ============================

       # ---- Ekranı temizle (sadece ayar değişince) ----
       self.video_panel.output.delete("1.0", tk.END)

       # Segment süresi
       self.video_panel.segment_time = int(STATE["segment_time"])
       self.video_panel.write(f"📌 Segment süresi güncellendi: {self.video_panel.segment_time} saniye\n")

       # Analiz modu
       self.video_panel.analysis_mode = STATE["analysis_mode"]
       self.video_panel.write(f"📌 Analiz modu: {self.video_panel.analysis_mode}\n")

       # TXT kaydetme
       self.video_panel.save_txt = STATE["save_txt"]
       self.video_panel.write(f"📌 TXT kaydetme: {self.video_panel.save_txt}\n")

       # ============================
       # 3) Whisper model güncelle
       # ============================
       new_model = STATE["whisper_model"]

       # Değişmediyse yükleme yapma
       if getattr(self.video_panel, "whisper_model_name", None) != new_model:
           try:
               self.video_panel.write(f"\n🔄 Whisper modeli yükleniyor: {new_model}...\n")
               
               self.video_panel.whisper_model = whisper.load_model(new_model)
               self.video_panel.whisper_model_name = new_model

               # Mic panel modeli
               self.mic_panel.mic_model = whisper.load_model(new_model)

               self.video_panel.write(f"✔️ Yeni model aktif: {new_model}\n")

           except Exception as e:
               self.video_panel.write(f"❌ Whisper modeli yükleme hatası: {e}\n")
       else:
           self.video_panel.write(f"\n✔️ Whisper modeli zaten aktif: {new_model}\n")



    # === Panel değiştirme fonksiyonları ===
    def switch_to(self, panel):
        if self.current_panel:
            self.current_panel.pack_forget()
        panel.pack(fill="both", expand=True)
        self.current_panel = panel

    def show_video(self):  self.switch_to(self.video_panel)
    def show_mic(self):    self.switch_to(self.mic_panel)
    def show_manual(self): self.switch_to(self.manual_panel)
    def show_records(self):
        self.records_panel.refresh()
        self.switch_to(self.records_panel)
    def show_settings(self): self.switch_to(self.settings_panel)

    def update_counter(self):
        self.counter_label_top.config(
            text=f"🔗 Toplam analiz edilen link: {STATE.get('link_count', 0)}"
        )

    def expand_button(self, key, icon):
        btn = self.menu_buttons[key]
        btn.configure(text=f"{icon}  {key}", width=12)

    def collapse_button(self, key, icon):
        btn = self.menu_buttons[key]
        btn.configure(text=icon, width=4)



# =====================================================================
#                       UYGULAMAYI BAŞLAT
# =====================================================================
if __name__ == "__main__":
    app = App()
    app.mainloop()
