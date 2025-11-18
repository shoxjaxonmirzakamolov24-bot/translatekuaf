import os
import tempfile
import math
from io import BytesIO
from langdetect import detect, DetectorFactory
import fitz  # PyMuPDF
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import openai
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, CallbackQueryHandler, filters

DetectorFactory.seed = 0

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
MAX_BYTES = 10 * 1024 * 1024  # 10 MB

if not TELEGRAM_TOKEN:
    raise RuntimeError("TELEGRAM_TOKEN muhit o'zgaruvchisi yo'q")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY muhit o'zgaruvchisi yo'q")

openai.api_key = OPENAI_API_KEY

# Supported language options (ko‘proq qo‘shing)
LANG_OPTIONS = {
    "auto": "Avto aniqlash",
    "en": "English",
    "ru": "Русский",
    "tr": "Türkçe",
    "uz": "O‘zbekcha",
    "de": "Deutsch",
    "fr": "Français"
}

def chunk_text(text, max_chars=2500):
    """Soddalashtirilgan chunker: bo'sh joylar bo'yicha bo'lib ketadi."""
    parts = []
    while text:
        if len(text) <= max_chars:
            parts.append(text)
            break
        # cut at last space before max_chars
        cut = text.rfind(" ", 0, max_chars)
        if cut == -1:
            cut = max_chars
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    return parts

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("PDF tarjima botiga xush kelibsiz! PDF yuboring (10 MBgacha).")

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc:
        await update.message.reply_text("Iltimos, PDF yuboring.")
        return
    if doc.file_size > MAX_BYTES:
        await update.message.reply_text("Fayl hajmi 10 MB dan oshmasligi kerak.")
        return
    if not doc.file_name.lower().endswith(".pdf"):
        await update.message.reply_text("Iltimos .pdf formatida yuboring.")
        return

    # saqlash
    file = await context.bot.get_file(doc.file_id)
    bio = BytesIO()
    await file.download_to_memory(out=bio)
    bio.seek(0)
    # vaqtincha saqlash konteksti uchun id saqlaymiz
    msg_id = update.message.message_id
    context.user_data["pdf_bytes"] = bio.read()
    context.user_data["orig_filename"] = doc.file_name

    # tilda aniqlash (sinov uchun birinchi sahifadagi matn)
    try:
        doc_fitz = fitz.open(stream=context.user_data["pdf_bytes"], filetype="pdf")
        text_sample = ""
        for i in range(min(1, doc_fitz.page_count)):
            page = doc_fitz.load_page(i)
            text_sample += page.get_text("text")
        doc_fitz.close()
        if text_sample.strip():
            detected = detect(text_sample)
        else:
            detected = "unknown"
    except Exception as e:
        detected = "unknown"

    # so'rov: qaysi tilda ekanligini tasdiqlash yoki qo'l bilan belgilash
    keyboard = []
    for code, name in LANG_OPTIONS.items():
        keyboard.append([InlineKeyboardButton(name if code != "auto" else "Avto aniqlash", callback_data=f"src|{code}")])
    await update.message.reply_text(
        f"Fayl qabul qilindi: {doc.file_name}\nAniqlangan til: {detected}\nQaysi til (manba) ekanligini tanlang yoki Avto aniqlashni tanlang:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data  # format: src|en yoki tgt|uz
    if data.startswith("src|"):
        src = data.split("|", 1)[1]
        context.user_data["src_lang"] = src
        # so'ngi: qaysi tilga tarjima qilinsin?
        keyboard = []
        for code, name in LANG_OPTIONS.items():
            keyboard.append([InlineKeyboardButton(name if code != "auto" else "Avto aniqlash", callback_data=f"tgt|{code}")])
        await q.edit_message_text("Qaysi tilga tarjima qilinsin? (target):", reply_markup=InlineKeyboardMarkup(keyboard))
    elif data.startswith("tgt|"):
        tgt = data.split("|", 1)[1]
        context.user_data["tgt_lang"] = tgt
        await q.edit_message_text(f"Tarjima boshlanmoqda... (manba: {context.user_data.get('src_lang')}, maqsad: {tgt})")
        # boshlash
        await process_and_send_translation(update, context)

async def process_and_send_translation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    pdf_bytes = context.user_data.get("pdf_bytes")
    if not pdf_bytes:
        await update.effective_message.reply_text("PDF topilmadi, iltimos qaytadan yuboring.")
        return
    src = context.user_data.get("src_lang", "auto")
    tgt = context.user_data.get("tgt_lang", "uz")
    # Extract text
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        full_text = ""
        for p in range(doc.page_count):
            page = doc.load_page(p)
            full_text += page.get_text("text") + "\n\n"
        doc.close()
    except Exception as e:
        await update.effective_message.reply_text("PDFni ochishda xatolik yuz berdi.")
        return

    if not full_text.strip():
        await update.effective_message.reply_text("PDF dan matn olinmayapti. Ehtimol scanned PDF. OCR qo‘shimcha talab qilinadi.")
        return

    # Agar src == auto → auto aniqlash:
    if src == "auto":
        try:
            src_detected = detect(full_text[:2000])
            src = src_detected
        except:
            src = "auto"

    # Tarjimani bo'laklab qilish
    parts = chunk_text(full_text, max_chars=3000)
    translated_parts = []
    try:
        for part in parts:
            prompt = f"Translate the following text to {LANG_OPTIONS.get(tgt, tgt)}. Keep formatting and newlines. If language detection: assume source is {src}.\n\nText:\n{part}"
            resp = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[{"role":"user","content":prompt}],
                max_tokens=4000
            )
            translated = resp.choices[0].message.content.strip()
            translated_parts.append(translated)
    except Exception as e:
        await update.effective_message.reply_text(f"Tarjima xatolik yuz berdi: {e}")
        return

    translated_full = "\n\n".join(translated_parts)

    # Yangi PDF yaratish (soddalashtirilgan: sahifa razmerini letter deb oldik va pur matn)
    try:
        out_buf = BytesIO()
        c = canvas.Canvas(out_buf, pagesize=letter)
        width, height = letter
        margin = 40
        textobject = c.beginText(margin, height - margin)
        textobject.setFont("Helvetica", 10)
        # split lines to fit page width
        for line in translated_full.splitlines():
            # wrap long lines manually
            while len(line) > 0:
                # approx chars per line (muyassar usul)
                max_chars = 90
                chunk = line[:max_chars]
                line = line[max_chars:]
                textobject.textLine(chunk)
                if textobject.getY() < margin:
                    c.drawText(textobject)
                    c.showPage()
                    textobject = c.beginText(margin, height - margin)
                    textobject.setFont("Helvetica", 10)
        c.drawText(textobject)
        c.save()
        out_buf.seek(0)
    except Exception as e:
        await update.effective_message.reply_text(f"PDF yaratishda xatolik: {e}")
        return

    # yuborish
    out_name = f"translated_{context.user_data.get('orig_filename','out')}"
    await context.bot.send_document(chat_id=update.effective_chat.id, document=InputFile(out_buf, filename=out_name))
    # tozalash user_data
    context.user_data.clear()

def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.PDF, handle_document))
    app.add_handler(CallbackQueryHandler(callback_query))
    print("Bot ishlayapti...")
    app.run_polling()

if __name__ == "__main__":
    main()