# 🎙️ Konuşma Videolarında Doğruluk Tespiti Sistemi

Python tabanlı, yapay zekâ destekli bir masaüstü uygulamasıdır. YouTube videolarından, yerel video dosyalarından, mikrofon kayıtlarından ve manuel girilen metinlerden elde edilen konuşmaları analiz ederek ifadelerin doğruluğunu değerlendirmeyi amaçlar.

## 🚀 Özellikler

- YouTube videolarından ve yerel dosyalardan ses çıkarma
- Whisper ile Türkçe konuşmaları metne dönüştürme
- OpenAI GPT-4o ile cümle bazlı doğruluk analizi
- Mikrofon üzerinden 10 saniyelik konuşma kaydı ve analizi
- Manuel metin analizi
- Analiz sonuçlarını TXT formatında kaydetme ve geçmiş kayıtları görüntüleme
- Özelleştirilebilir Whisper modeli, ses segment süresi ve kullanıcı arayüzü teması

## 🛠️ Kullanılan Teknolojiler

| Teknoloji | Kullanım amacı |
| --- | --- |
| Python | Uygulama geliştirme |
| Tkinter & ttkbootstrap | Masaüstü kullanıcı arayüzü |
| OpenAI Whisper | Konuşmadan metne dönüştürme (STT) |
| OpenAI GPT-4o API | Yapay zekâ destekli metin ve doğruluk analizi |
| yt-dlp | YouTube videolarından ses indirme |
| FFmpeg | Ses dönüştürme ve segmentlere ayırma |
| SoundDevice, SciPy & NumPy | Ses kaydı ve ses verisi işleme |
| JSON | Uygulama ayarlarının saklanması |

## ⚙️ Kurulum ve Çalıştırma

1. Python 3 ve FFmpeg'i bilgisayarınıza kurun.
2. Proje klasöründe gerekli kütüphaneleri yükleyin:

   ```bash
   pip install ttkbootstrap yt-dlp openai-whisper openai sounddevice scipy numpy
   ```

3. Python dosyasındaki `FFMPEG_EXE` değişkenini bilgisayarınızdaki FFmpeg konumuna göre düzenleyin.
4. OpenAI API anahtarınızı işletim sisteminizde `OPENAI_API_KEY` ortam değişkeni olarak tanımlayın ve kaynak koddaki istemci tanımını aşağıdaki şekilde güncelleyin:

   ```python
   client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
   ```

5. Uygulamayı başlatın:

   ```bash
   python konusmadogruluktespit.py
   ```

## 📌 Çalışma Mantığı

**Video / Ses / Metin → Metin Dökümü → Cümle Bazlı Analiz → Sonuçların Görüntülenmesi ve Kaydedilmesi**

Whisper, ses verisini metne dönüştürür. Uygulama metindeki ifadeleri ayırır ve GPT-4o ile değerlendirerek sonuçları *Doğru*, *Hatalı* veya *Emin değilim* şeklinde sunar.

> **Not:** Analizler yapay zekâ modelinin değerlendirmelerine dayanır; bağımsız kaynak doğrulaması veya kesin bir doğruluk garantisi sunmaz. Analiz edilen metinler OpenAI API'sine gönderilir. API anahtarları ve kişisel analiz kayıtları GitHub deposuna eklenmemelidir.
