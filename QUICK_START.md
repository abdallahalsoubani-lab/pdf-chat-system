# ⚡ البداية السريعة

## 🎯 3 خطوات للتشغيل

### 1. ثبّت Dependencies
```bash
pip install -r requirements.txt
```

### 2. اضبط API Keys
```bash
cp .env.example .env
nano .env
```

**ضع على الأقل:**
```env
OPENAI_API_KEY=sk-proj-YOUR_KEY
```

### 3. شغّل
```bash
python pdf_api.py
```

ثم افتح `pdf_frontend.html` في المتصفح.

---

## 🌐 للنشر على Google Cloud VM

```bash
# على الـ VM
git clone YOUR_REPO demo-app
cd demo-app
nano .env  # أضف API Keys
./run.sh
```

---

## 🧪 اختبار

```bash
curl http://localhost:8000/health
```

أو افتح: http://localhost:8000/docs

---

**🚀 جاهز!**

