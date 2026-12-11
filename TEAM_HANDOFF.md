# دليل تسليم وتشغيل بيانات Stage 2

## تشغيل ETL

تأكدوا من تثبيت SQL Server وأداة `sqlcmd`، ومن وجود ملف المصدر داخل `data/source`. من PowerShell في مجلد المشروع شغلوا:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SQLSERVER_SERVER = "localhost"
python etl\run_etl.py
```

يستخدم السكريبت Windows Authentication. يمكن تغيير `SQLSERVER_SERVER` لاسم الخادم أو الـinstance، مثل `SERVER\SQLEXPRESS`. يحتاج حساب Windows إلى صلاحيات إنشاء قاعدة `superstore_dw` وإنشاء الجداول واستبدالها.

كل تشغيل يعيد إنشاء جداول المستودع ثم يحمل البيانات من ملف Excel؛ خذوا نسخة احتياطية أولًا إذا أردتم الاحتفاظ بالحالة الموجودة. المشروع يستخدم SQL Server فقط ولا يحتاج MySQL أو كلمة مرور له.

## مخرجات التشغيل

- قاعدة SQL Server: `superstore_dw`.
- بيانات نظيفة: `data/processed/cleaned_sales.csv`.
- تقرير الجودة: `data/processed/data_quality_report.json`.
- سكربت T-SQL كامل: `database/superstore_dw_import.sql`.

الملف الأساسي هو `etl/run_etl.py`. السكريبت `etl/load_sqlserver.py` مدخل توافق قديم يستدعي خط ETL نفسه؛ لا توجد مرحلة نقل بين قاعدتي بيانات.

## استيراد T-SQL يدويًا

يمكن فتح `database/superstore_dw_import.sql` في SSMS وتشغيله، أو من الطرفية:

```powershell
sqlcmd -S localhost -E -C -b -i database\superstore_dw_import.sql
```

هذا السكريبت يحذف جداول المشروع ويعيد إنشائها وتحميلها داخل `superstore_dw`. راجعوا الخادم واسم القاعدة قبل تشغيله.

## إنشاء نسخة .bak

بعد تحميل SQL Server، اتصلوا بـ`localhost` في SSMS باستخدام Windows Authentication. من Object Explorer اختاروا **Databases > superstore_dw > Tasks > Back Up...**، ثم **Full** و**Database**، وحددوا ملف الوجهة واضغطوا **OK**. أنشئوا نسخة جديدة بعد أي تحديث تريدون حفظه. ملف `.bak` نسخة SQL Server أصلية، ولا يُنتجه سكريبت ETL.

## الجداول والعلاقات

`fact_sales` فيه 9,994 صفًا بمستوى سطر المنتج. `fact_returns` فيه 227 صفًا بمستوى الطلب المرتجع. ترتبط الوقائع بالأبعاد عبر المفاتيح الموجودة في `docs/schema.png`، ومخطط SQL Server في `sql/schema.sql`.

في `dim_customer`، كل معلومات العميل المتاحة في جدول واحد. `customer_id` و`customer_base_id` متطابقان (2,501 قيمة). أسماء العملاء 793 فقط، لذا الاسم غير فريد ويظل حقلًا وصفيًا؛ المفتاح الأجنبي في `fact_sales` هو `customer_key`.

نوع النموذج **Snowflake Schema + Fact Constellation (Galaxy)**: `dim_geography` يرتبط بـ`dim_region`، والمنطقة بُعد مشترك بين `fact_sales` و`fact_returns`.

## Power BI والاستعلامات

في Power BI اختاروا موصل **SQL Server**، ثم الخادم `localhost` وقاعدة `superstore_dw` وطريقة **Windows Authentication**. اربطوا `fact_sales` بالأبعاد باستخدام المفاتيح، واستخدموا `dim_date` كتقويم كامل من 2012-01-01 إلى 2016-12-31. لحساب الطلبات المرتجعة استخدموا `fact_returns`، ولا تجمعوا `is_returned` لأن العلامة تتكرر على سطور الطلب.

مثال مبيعات وربح حسب السنة والفئة:

```sql
SELECT d.[year], p.category,
       ROUND(SUM(f.sales), 2) AS sales,
       ROUND(SUM(f.profit), 2) AS profit,
       SUM(f.quantity) AS units
FROM dbo.fact_sales AS f
JOIN dbo.dim_date AS d ON d.date_key = f.order_date_key
JOIN dbo.dim_product AS p ON p.product_key = f.product_key
GROUP BY d.[year], p.category
ORDER BY d.[year], p.category;
```

مثال الطلبات المرتجعة حسب المنطقة:

```sql
SELECT r.region_name, COUNT(*) AS returned_orders
FROM dbo.fact_returns AS f
JOIN dbo.dim_region AS r ON r.region_key = f.region_key
GROUP BY r.region_name
ORDER BY returned_orders DESC;
```

## توزيع الشغل

- التحليل: CSV أو `fact_sales` مع الأبعاد.
- Power BI: اتصال SQL Server وبناء العلاقات والمقاييس.
- التوثيق والعرض: مستوى تفاصيل كل Fact، وملاحظات الجودة وحدود المصدر.
- عند تعديل ETL: حدّثوا `etl/run_etl.py` وشغلوه، ثم راجعوا أعداد الجداول في تقرير الجودة.
