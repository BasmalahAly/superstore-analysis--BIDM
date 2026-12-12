# مشروع تحليل مبيعات ومتجر Superstore

مشروع أكاديمي لتحليل المبيعات والربحية والخصومات والطلبات المرتجعة باستخدام بيانات Superstore USA. هذا المشروع في Stage 2 يجهز البيانات وينشئ مستودع بيانات على **Microsoft SQL Server فقط**.

## التشغيل السريع على Windows

المتطلبات: Python 3.10 أو أحدث، SQL Server، وأداة `sqlcmd` متاحة في PATH. يستخدم الاتصال الافتراضي Windows Authentication إلى `localhost`.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SQLSERVER_SERVER = "localhost"
python etl\run_etl.py
```

يمكن تغيير الخادم إلى اسم جهاز أو instance مثل `SERVER\SQLEXPRESS`. يحتاج حساب Windows صلاحية إنشاء قاعدة `superstore_dw` وإنشاء/حذف الجداول فيها. لا توجد حاجة إلى MySQL أو كلمة مرور قاعدة بيانات.

**تنبيه:** كل تشغيل كامل يعيد إنشاء جداول المستودع داخل `superstore_dw` ثم يعيد تحميلها من ملف Excel الأصلي. خذوا نسخة احتياطية قبل التشغيل إذا كانت هناك بيانات تريدون الاحتفاظ بها.

## ما الذي ينتجه التشغيل؟

- `data/processed/cleaned_sales.csv`: البيانات النظيفة على مستوى سطر المنتج.
- `data/processed/data_quality_report.json`: نتائج فحص الجودة وأعداد الجداول المحملة على SQL Server.
- `database/superstore_dw_import.sql`: سكربت T-SQL مستقل يعيد إنشاء المخطط وتحميل البيانات.
- قاعدة `superstore_dw` على SQL Server المحلي.

`etl/run_etl.py` ينفذ Extract وTransform وLoad إلى SQL Server. `etl/load_sqlserver.py` متروك كمدخل توافق قديم ويشغل نفس خط ETL الكامل؛ استخدموا `run_etl.py` في التشغيل المعتاد.

## ملفات المشروع

- `sql/schema.sql`: مخطط Microsoft SQL Server، مع المفاتيح والقيود والفهارس.
- `etl/run_etl.py`: قراءة البيانات وتنظيفها وبناء الأبعاد والوقائع وتحميل SQL Server وتحديث المخرجات.
- `database/superstore_dw_import.sql`: نسخة T-SQL جاهزة للاستيراد عبر SSMS أو sqlcmd.
- `docs/schema.png` و`docs/schema.svg`: رسم المخطط.
- `README.md` و`TEAM_HANDOFF.md`: شرح المشروع وتعليمات تسليم الفريق.
- `data/source/Sample_Superstore_USA_original.xls`: ملف المصدر الأصلي، لا تعدلوه.

## النسخ الاحتياطي بصيغة .bak

ملف `.bak` الأصلي يُنشأ من SQL Server. بعد تشغيل ETL وتحديث قاعدة البيانات، افتحوا SSMS واتصلوا بالخادم نفسه، ثم اختاروا **Databases > superstore_dw > Tasks > Back Up...**. اختاروا **Full** و**Database** ثم حددوا مكان الحفظ واضغطوا **OK**. تأكدوا من إنشاء نسخة جديدة بعد أي تحميل تريدون حفظه؛ ETL لا ينشئ `.bak` تلقائيًا.

## نموذج البيانات

**تصنيف المخطط:** Snowflake Schema مع Fact Constellation (Galaxy). يرتبط `dim_geography` بـ`dim_region`. ويشترك `fact_sales` و`fact_returns` في `dim_region`.

- `fact_sales`: صف واحد لكل سطر منتج من الطلب، 9,994 صفًا. يحتوي المقاييس Sales وQuantity وDiscount وProfit وShipping Cost.
- `fact_returns`: صف واحد لكل طلب مرتجع، 227 صفًا. تاريخ الإرجاع غير موجود في المصدر ولا يتم تخمينه.
- `dim_date`: تقويم يومي متصل من 2012-01-01 إلى 2016-12-31، بإجمالي 1,827 يومًا.
- `dim_customer`: يحتوي Customer ID وCustomer Base ID والاسم والقطاع. حسب قاعدة المشروع، `customer_base_id` يساوي `customer_id` تمامًا. الاسم وصفي؛ لدى المصدر 793 اسمًا فريدًا مقابل 2,501 معرفًا، لذلك الربط في الوقائع يتم باستخدام المفتاح `customer_key`.
- الأبعاد الأخرى: `dim_product` و`dim_geography` و`dim_region` و`dim_ship_mode` و`dim_order_priority`.

انظر [رسم المخطط](docs/schema.png) أو [نسخة SVG](docs/schema.svg). مخطط SQL Server هو [sql/schema.sql](sql/schema.sql).

## التنظيف والجودة

- توحيد النصوص والتواريخ، والحفاظ على الرمز البريدي المفقود كـ`NULL` لأنه اختياري.
- عند غياب قيمة مطلوبة أو عدم صلاحيتها، يوقف ETL التشغيل ويذكر الحقل بدل اختراع قيمة.
- لا توجد صفوف كاملة مكررة أو `Row ID` مكرر في المصدر الحالي. تكرار `Order ID` متوقع لأن الطلب قد يتضمن عدة منتجات.
- يتحقق ETL من علاقات المفاتيح الخارجية بعد التحميل. النتيجة الحالية 0 علاقة مفقودة.
- هناك 11 طلبًا فيها أسطر من مناطق مختلفة؛ يحتفظ `fact_sales` بمنطقة كل سطر. ولطلب مرتجع واحد اختلفت منطقة ورقة Returns عن أغلبية سطور الطلب، تم اعتماد منطقة الأغلبية في `fact_returns` مع حفظ القيمة المصدرية في `source_region`.

## الاتصال والتحليل

في Power BI أو SSMS استخدموا موصل SQL Server، واكتبوا الخادم (افتراضيًا `localhost`) وقاعدة البيانات `superstore_dw`، ثم اختاروا Windows Authentication. اربطوا الأبعاد بجدول الوقائع عبر المفاتيح الموجودة في المخطط. لا تجمعوا `is_returned` لعد الطلبات المرتجعة لأنه يتكرر على أسطر المنتجات؛ استخدموا `fact_returns` أو عدد `order_id` المميز.

حدود البيانات: تشمل المبيعات الفترة من 2012 إلى 2015، والشحن حتى 2016-01-06. البيانات لا تحتوي أسباب الإرجاع أو تاريخ الإرجاع أو تكلفة مخزون منفصلة.

## تطبيق Python Dashboard

يوفر `app.py` لوحة تفاعلية بـ Streamlit تقرأ مباشرة من جداول SQL Server داخل `superstore_dw`؛ ولا تستخدم ملف البيانات الخام أو CSV كمصدر للوحة. تتضمن مؤشرات المبيعات والربح والهامش والطلبات ومتوسط قيمة الطلب والكمية والخصومات والمرتجعات، مع فلاتر للتاريخ والمنطقة والفئة والفئة الفرعية والقطاع والمنتج.

### تشغيل اللوحة على Windows

بعد تحميل مستودع البيانات إلى SQL Server، أنشئ البيئة وثبّت المتطلبات (بما فيها المكتبات الخاصة باللوحة):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SQLSERVER_SERVER = "localhost\SQLEXPRESS"
$env:SQLSERVER_DATABASE = "superstore_dw"
streamlit run app.py
```

تستخدم اللوحة Windows Authentication. يتطلب الاتصال تثبيت تعريف ODBC لـ SQL Server؛ تختار اللوحة تلقائيًا Driver 18 أو Driver 17 أو تعريف `SQL Server` المتاح. ويمكن ضبط `SQLSERVER_DRIVER` إذا أردت اختيار تعريف محدد. غيّر `SQLSERVER_SERVER` إلى اسم الخادم أو الـinstance مثل `SERVER\SQLEXPRESS` عند الحاجة، أو عدّل الخادم وقاعدة البيانات والتعريف من قسم **Warehouse connection** في الشريط الجانبي.

### تحميل قاعدة البيانات بدون SSMS أو sqlcmd

بعد تثبيت SQL Server Express، افتح PowerShell في مجلد المشروع وشغّل:

```powershell
.\.venv\Scripts\python.exe database\load_warehouse.py
```

يستخدم هذا السكريبت ملف `database/superstore_dw_import.sql` وتعريف ODBC المثبت، ويطلب كتابة `REBUILD` فقط إذا كانت قاعدة `superstore_dw` موجودة بالفعل لأن ملف الاستيراد يعيد إنشاء جداولها. عند تثبيت Express بالاسم الافتراضي `SQLEXPRESS`، استخدم `localhost\SQLEXPRESS` لخادم الداشبورد.

### نشر اللوحة على Streamlit Community Cloud

Community Cloud لا يستطيع الوصول إلى SQL Server المثبت على جهازك. للنشر، أنشئ نسخة SQLite من استعلام مستودع البيانات بعد تحميله محليًا، ثم ارفع ملف قاعدة البيانات الناتج إلى GitHub:

```powershell
$env:SQLSERVER_SERVER = "localhost\SQLEXPRESS"
$env:SQLSERVER_DATABASE = "superstore_dw"
.\.venv\Scripts\python.exe database\export_dashboard_snapshot.py
git add data/deploy/superstore_dashboard.sqlite
git commit -m "Add dashboard database snapshot"
git push
```

الملف الناتج نسخة قاعدة بيانات للوحة مأخوذة مباشرة من جداول `superstore_dw`، وليس من ملف البيانات الخام. في [Streamlit Community Cloud](https://share.streamlit.io/) اختاروا هذا المستودع، الفرع `main`، وملف `app.py`. سيستخدم التطبيق نسخة قاعدة البيانات عند التشغيل على Linux، بينما يستمر التشغيل المحلي على Windows بالاتصال بـ SQL Server. بعد تحديث المستودع، أعيدوا تشغيل التطبيق المنشور ليقرأ النسخة الجديدة.

**ملاحظة:** نسخة SQLite المنشورة ثابتة حتى تصديرها ورفعها مرة أخرى؛ وهي مناسبة لعرض المشروع. لا تضعوا كلمات مرور أو بيانات اتصال سرية في المستودع. النشر يحتاج تسجيل الدخول وربط حساب Streamlit بـ GitHub من المتصفح.

### ملاحظات تفسير المرتجعات

مصدر المرتجعات يحدد `Order ID` فقط ولا يحدد المنتج أو الكمية أو القيمة المرتجعة أو سبب الإرجاع. لذلك تُحسب الطلبات ومعدلات الإرجاع على مستوى الطلب. تعرض مقارنة الفئات الطلبات المرتجعة التي احتوت على الفئة؛ قد يظهر الطلب متعدد الفئات ضمن أكثر من فئة، وهذا لا يثبت أن منتجًا من تلك الفئة هو الذي أُرجع. لا تعرض اللوحة تكلفة مالية للمرتجعات لعدم توفرها في المستودع.

انظر [Dashboard results report](docs/dashboard_results_report.md) لمؤشرات الأداء والنتائج والتوصيات المستخرجة من مستودع البيانات.
