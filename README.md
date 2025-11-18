# Telegram PDF Translator Bot (uzbek)

Bu bot foydalanuvchidan PDF oladi (10 MBgacha), PDF tilini so‘raydi, qaysi tilga tarjima qilish kerakligini so‘raydi, matnni tarjima qiladi va yangi PDF qaytaradi.

Talablar:
- Python 3.10+
- Telegram bot token (TELEGRAM_TOKEN)
- OpenAI API key (OPENAI_API_KEY) yoki boshqa tarjima APIsi
- (ixtiyoriy) Tesseract OCR agar scanned PDFlarni qo‘llamoqchi bo‘lsangiz

O‘rnatish:
1. Virtual environment yarating:
   python -m venv venv
   source venv/bin/activate

2. Paketlarni o‘rnatish:
   pip install -r requirements.txt

3. Muhit o‘zgaruvchilarini sozlang:
   export TELEGRAM_TOKEN="token"
   export OPENAI_API_KEY="sk-..."

Ishga tushirish:
   python bot.py

Eslatma:
- Hujjat hajmi 10 MB dan oshsa, bot rad etadi.
- Hozirgi misolda matnli PDFlar qo‘llanadi. Agar scanned (rasm) PDFlarni qo‘llash kerak bo‘lsa, pytesseract va tesseract o‘rnatishni qo‘shing.
- Tarjima uchun OpenAI limitlari va token split kerak bo‘ladi — kodda bo‘laklab yuborish bor.