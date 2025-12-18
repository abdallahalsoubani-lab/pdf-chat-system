# 📄 PDF Chat - Arabic RAG System

نظام محادثة ذكي مع ملفات PDF بالعربية مع دقة عالية.

## ✨ المميزات

- 🔍 **OCR متطور**: Google Document AI + Tesseract
- 📊 **استخراج الجداول**: تلقائي
- 🧠 **بحث ذكي**: Vector search + Re-ranking
- 💬 **إجابات دقيقة**: GPT-4 مع prompts محسّنة
- 📚 **مراجع واضحة**: رقم الصفحة والقسم
- 🌐 **واجهة عربية**: RTL كاملة

## 🚀 التشغيل السريع

```bash
# 1. ثبّت Dependencies
pip install -r requirements.txt

# 2. اضبط API Keys
cp .env.example .env
nano .env  # عبّي المفاتيح

# 3. شغّل السيرفر
python pdf_api.py

# 4. افتح الواجهة
open pdf_frontend.html
```

## 📡 API Endpoints

- `POST /ingest` - رفع PDF
- `POST /chat` - محادثة
- `GET /docs` - قائمة المستندات
- `DELETE /docs/{doc_id}` - حذف

## 🔑 API Keys المطلوبة

### إلزامي:
- **OPENAI_API_KEY** من https://platform.openai.com/api-keys

### موصى به:
- **COHERE_API_KEY** من https://dashboard.cohere.com/api-keys

### اختياري:
- **Google Cloud** credentials للـ OCR

## 📚 الوثائق

- `README.md` - هذا الملف
- افتح `http://localhost:8000/docs` للـ API docs

## 🌐 Production (Google Cloud VM)

```bash
# على الـ VM
git clone YOUR_REPO demo-app
cd demo-app
nano .env  # أضف API Keys
./run.sh
```

**IP:** http://34.132.130.63:8000

## 📊 الأداء

- معالجة PDF: 2-5 ثواني
- إجابة سؤال: 2-5 ثواني
- دقة: ~95%
- تكلفة: ~$0.33 لكل ملف (50 صفحة + 10 أسئلة)

## 🔒 الأمان

- ✅ API Keys في `.env` (مش في الكود)
- ✅ `.gitignore` يحمي المفاتيح
- ⚠️ للإنتاج: أضف Authentication & Rate Limiting

## 📞 المساعدة

للأسئلة أو المشاكل:
- افتح issue على GitHub
- راجع الوثائق الكاملة

---

**صُنع بـ ❤️ للمجتمع العربي**

