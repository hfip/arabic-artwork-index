# فهرس البوسترات والـ Logos العربية الرسمية

فهرس آلي يتحدث باستمرار لرصد **البوسترات والشعارات العربية الرسمية** للأفلام والمسلسلات.

المشروع مستوحى من أسلوب المستودعات التي تبني بيانات مفتوحة عبر GitHub Actions وتعرضها على GitHub Pages، ويجمع بين:

- فحص TMDB للصور ذات اللغة العربية (`ar`)
- فحص متجر Apple / iTunes وApple TV في السعودية (`country=sa`, `lang=ar_sa`)
- كشف الفجوات: عنوان لديه عمل فني عربي رسمي خارج TMDB، لكنه ناقص على TMDB

اللوحة تعمل مباشرة حتى قبل إضافة مفتاح TMDB، بالاعتماد على المصادر العامة من Apple السعودية. بعد إضافة المفتاح يتفعل فحص TMDB الكامل ومطابقة الفجوات.

## المخرجات

| الملف | المحتوى |
| --- | --- |
| `data/catalog.json` | فهرس قابل للبحث مع حالة البوستر والشعار والروابط |
| `data/gaps.json` | عناوين ناقصة على TMDB مرتبة حسب الأولوية |
| `data/recent_updates.json` | سجل التحديثات الجديدة |
| `data/stats.json` | إحصاءات التغطية وآخر تحديث |
| `data/arabic_artwork.sqlite` | قاعدة SQLite خفيفة للبحث |
| `docs/` | لوحة عربية RTL جاهزة لـ GitHub Pages |

نسخة مطابقة من ملفات البيانات تُنسخ إلى `docs/data/` حتى تقرأها اللوحة مباشرة.

## التشغيل محلياً

يتطلب Python 3.12 أو أحدث.

```bash
python -m pip install -r requirements.txt
python -m arabic_artwork_index --max-titles 80
python -m http.server 8080 --directory docs
```

ثم افتح `http://localhost:8080`.

بدون مفتاح TMDB يعمل الفحص في الوضع العام:

```bash
python -m arabic_artwork_index --max-titles 40
```

مع المفتاح:

```bash
export TMDB_API_KEY=your_key_here
python -m arabic_artwork_index --max-titles 80
```

## إضافة `TMDB_API_KEY` إلى GitHub Secrets

لا تضع المفتاح داخل الملفات أو داخل المحادثة العامة. أضفه كسر في المستودع:

1. افتح المستودع على GitHub: `hfip/arabic-artwork-index`
2. ادخل إلى **Settings → Secrets and variables → Actions**
3. اضغط **New repository secret**
4. الاسم: `TMDB_API_KEY`
5. القيمة: مفتاح TMDB v3 من [إعدادات API في TMDB](https://www.themoviedb.org/settings/api)
6. احفظ السر

بعد ذلك شغّل يدوياً workflow باسم **Update Arabic Artwork Index** من تبويب Actions، أو انتظر التشغيل اليومي.

الحصول على المفتاح:

1. أنشئ حساباً على [themoviedb.org](https://www.themoviedb.org/)
2. من إعدادات الحساب افتح قسم API
3. اطلب مفتاح Developer واختر الاستخدام غير التجاري إن كان ذلك مناسباً
4. انسخ **API Key** وليس كلمة المرور

## تفعيل GitHub Pages

1. من المستودع افتح **Settings → Pages**
2. Source: **Deploy from a branch**
3. Branch: `main` والمجلد `/docs`
4. احفظ وانتظر حتى يظهر رابط اللوحة

اللوحة ثابتة ولا تحتاج خطوة بناء عند الزيارة.

## GitHub Actions

- `update-index.yml`: تشغيل يومي + تشغيل يدوي مع `max_titles`. يمرر `secrets.TMDB_API_KEY`، يحدّث البيانات وSQLite، ويدفع إلى `main` فقط عند تغيّر فعلي في الفهرس.
- `ci.yml`: يشغّل `pytest` عند الدفع وطلبات الدمج.

## الاختبارات

```bash
pytest -q
```

تغطي الاختبارات التصنيف، كشف الفجوات، الفروقات التراكمية، وتحليل استجابات TMDB وiTunes وApple TV.

## الاستخدام في تطبيقات الوسائط

راجع [`llms.txt`](llms.txt) لوصف المخطط وطريقة البحث عبر JSON أو SQLite. التطبيقات مثل Plex وInfuse وJellyfin يمكنها المطابقة عبر `tmdb_id` ثم استخدام `arabic_poster.url` و`arabic_logo.url`.

## تنويه

هذا المنتج يستخدم واجهة TMDB لكنه غير معتمد أو موثّق من TMDB. الصور والبيانات الوصفية ملك لأصحابها. المشروع لا يستضيف ملفات فيديو.
