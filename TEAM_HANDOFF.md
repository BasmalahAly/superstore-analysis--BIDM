# دليل أعضاء الفريق - استلام وتشغيل بيانات Stage 2

## ابدأ من هنا

1. انسخوا مجلد المشروع كاملًا أو نزّلوا ملفات المشروع من Git. احتفظوا ببنية المجلدات؛ السكربت يستخدم مسارات نسبية.
2. تأكدوا أن `data/source/Sample_Superstore_USA_original.xls` موجود. هذه نسخة المصدر الأصلية ولا تعدلوا عليها.
3. افتحوا PowerShell في مجلد المشروع ونفذوا:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "ضع_كلمة_مرور_MySQL_هنا"
python etl\run_etl.py
```

غيّروا قيمة `MYSQL_PASSWORD` إلى كلمة مرور MySQL عندكم. السكربت ينشئ قاعدة `superstore_dw` ويطبق `sql/schema.sql` ثم يحمل البيانات. كل تشغيل ينفذ تحميلًا كاملًا من المصدر ويستبدل محتوى جداول المستودع بهذه النسخة من البيانات. لو حساب MySQL لا يملك صلاحية إنشاء قواعد بيانات، أنشئوا `superstore_dw` أولًا من MySQL Workbench، وبعدها شغّلوا السكربت بحساب يملك صلاحية إنشاء الجداول والكتابة. ويمكن بدلًا من ذلك استيراد نسخة SQL الجاهزة في القسم أدناه. لا تشاركوا كلمة المرور في Git أو ملفات الفريق. لو سياسة PowerShell تمنع تفعيل البيئة، نفذوا تثبيت المتطلبات ثم السكربت من البيئة المعتادة.

## الملفات التي ستستخدمونها

في `dim_customer` يوجد `customer_base_id` بعد حذف آخر 4 أحرف من Customer ID. ستجدون 793 قيمة فريدة مقابل 2,501 ID أصلي؛ تفسير اللاحقة ككود منطقة غير موثق في الملف، لذا استخدموا العمود كمفتاح تجميع مستنتج ولا تعرضوا الرقم كحقيقة مؤكدة عن الأشخاص.

- التحليل في Python أو Excel/Power BI: `data/processed/cleaned_sales.csv` (يتضمن customer_base_id) أو قاعدة MySQL `superstore_dw` على خادم MySQL المحلي أو خادم الفريق.
- ملف مصدر للمقارنة والتدقيق: `data/source/Sample_Superstore_USA_original.xls`.
- تصميم الجداول والعلاقات: `docs/schema.png` أو `docs/schema.svg`، ومخطط الجداول في `sql/schema.sql`.
- أعداد الصفوف وملاحظات جودة البيانات: `data/processed/data_quality_report.json`.
- تفاصيل التعريفات والحدود: `README.md`.

## نوع المخطط وسياسة ETL

المستودع **Snowflake Schema + Fact Constellation (Galaxy)**: `dim_geography` ترتبط بـ`dim_region`، و`dim_region` بُعد مشترك بين `fact_sales` و`fact_returns`. تحتفظ `fact_sales.region_key` بمفتاح مباشر إلى البعد المشترك لتوحيد التحليل الإقليمي بين الـFact Tables.

خطوات ETL واضحة في `etl/run_etl.py`: `extract()` لقراءة الأوراق الثلاث، `transform()` للتنظيف وبناء الأبعاد والـFacts، و`load()` لإنشاء مخطط MySQL وتحميله.

سياسة Missing Values: أي قيمة ناقصة أو غير صالحة في حقل إلزامي توقف ETL وتظهر الحقل المتأثر؛ لا نخترع قيمًا بديلة. `Postal Code` اختياري ويُترك `NULL` عند فقده. لم تظهر قيم ناقصة في الملف الحالي.


## استيراد نسخة قاعدة البيانات الجاهزة

يوجد تصدير كامل في `database/superstore_dw_dump.sql`. لو MySQL مثبت وأمر `mysql` متاح في PATH، افتحوا **Command Prompt (cmd)** من مجلد المشروع ونفذوا:

```cmd
mysql -u root -p < database\superstore_dw_dump.sql
```

سيُطلب منكم إدخال كلمة مرور MySQL داخل الطرفية. الاستيراد يعيد إنشاء جداول المستودع ويحمّل البيانات. أو شغّلوا `python etl\run_etl.py` بالطريقة السابقة لإعادة بناء المستودع مباشرة من ملف المصدر.

## نسخة Microsoft SQL Server وإنشاء .bak

تم تجهيز قاعدة ثانية باسم `superstore_dw` على SQL Server المحلي (`localhost`) باستخدام Windows Authentication. قاعدة MySQL ما زالت موجودة كما هي. ملفات `.sql.backup` نسخ نصية من سكربتات SQL وليست ملفات قاعدة بيانات `.bak`.

لتحميل/تحديث نسخة SQL Server من MySQL:

```powershell
$env:MYSQL_PASSWORD = "كلمة مرور MySQL"
python etl\load_sqlserver.py
```

أو افتحوا `database/superstore_dw_sqlserver_import.sql` في SSMS ونفذوه. سيعيد إنشاء جداول مشروع Stage 2 داخل `superstore_dw` ثم يحمّلها.

لعمل الـbackup يدويًا في SSMS: اتصلوا بـ`localhost` باستخدام Windows Authentication، ومن Object Explorer اختاروا **Databases > superstore_dw > Tasks > Back Up...**. خلو النوع **Full** والمكوّن **Database**، ثم من **Destination** اختاروا **Disk > Add** وحددوا اسمًا مثل `superstore_dw.bak` واضغطوا **OK**. اختاروا مجلدًا تسمح صلاحياته لحساب خدمة SQL Server بالكتابة؛ مجلد النسخ الاحتياطي الافتراضي خيار مناسب. [خطوات Microsoft](https://learn.microsoft.com/en-us/sql/relational-databases/backup-restore/quickstart-backup-restore-database?view=sql-server-ver17).

## اتصال Power BI بـMySQL

في Power BI اختاروا موصل MySQL Database، واكتبوا اسم الخادم والمنفذ (عادة `localhost:3306`) وقاعدة البيانات `superstore_dw`. حمّلوا `fact_sales` والأبعاد واربطوا مفاتيحها. يحتوي `dim_date` تقويمًا متصلًا من 2012-01-01 إلى 2016-12-31. استخدموه لتاريخ الطلب كعلاقة أساسية، واربطوا `ship_date_key` بعلاقة غير نشطة عند الحاجة. `fact_returns` على مستوى الطلب؛ استخدموا `COUNTROWS(fact_returns)` أو عدّوا `DISTINCT order_id` لتجنب تكرار العد بسبب أسطر المنتجات. لا تجمعوا `is_returned` لحساب عدد الطلبات المرتجعة.

## فتح MySQL وتنفيذ الاستعلامات

افتحوا جلسة MySQL:

```powershell
mysql -u root -p superstore_dw
```

مبيعات وربح حسب السنة والفئة:

```sql
SELECT d.year, p.category,
       ROUND(SUM(f.sales), 2) AS sales,
       ROUND(SUM(f.profit), 2) AS profit,
       SUM(f.quantity) AS units
FROM fact_sales f
JOIN dim_date d ON d.date_key = f.order_date_key
JOIN dim_product p USING (product_key)
GROUP BY d.year, p.category
ORDER BY d.year, p.category;
```

عدد الطلبات المرتجعة حسب المنطقة:

```sql
SELECT r.region_name, COUNT(*) AS returned_orders
FROM fact_returns f
JOIN dim_region r USING (region_key)
GROUP BY r.region_name
ORDER BY returned_orders DESC;
```

## تقسيم شغل مقترح

- عضو التحليل: يستخدم CSV أو FactSales مع الأبعاد لتحليل المبيعات والربحية.
- عضو Power BI: يربط جداول المستودع ويصمم العلاقات والمقاييس.
- عضو التوثيق/العرض: يشرح مستوى تفاصيل كل Fact وملاحظات الجودة وحدود البيانات.
- أي تعديل على قواعد ETL: يكون في `etl/run_etl.py` ثم يعاد تشغيله، وبعدها تُراجع أعداد الجداول في `data_quality_report.json`.

لا تحسبوا المرتجعات بجمع `is_returned` للحصول على عدد الطلبات؛ السجل يمثل سطر منتج، وقد يحتوي الطلب أكثر من سطر. استخدموا `fact_returns` أو عدّوا `DISTINCT order_id`.
