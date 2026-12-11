<<<<<<< HEAD
# Stage 2 - مستودع البيانات وعمليات ETL

هذا المجلد يحتوي التسليم التنفيذي للمرحلة الثانية من مشروع BIDM باستخدام بيانات Sample Superstore (USA). اقرأ ملف [تعليمات الفريق](TEAM_HANDOFF.md) لو عايز تبدأ تشغيل المشروع خطوة بخطوة.

## ما الذي يطلبه ملف التكليف؟

ملف متطلبات المقرر المرفق يحدد سبع مراحل للمشروع. هذه الحزمة تنفذ مرحلة **Data Warehouse & ETL** فقط: تجهيز البيانات، تنظيفها، تحميلها، تصميم Snowflake Schema مع Fact Constellation وتوثيق الجداول. عمليات OLAP والتحليل وData Mining والـdashboards وكتابة التوصيات مذكورة في مراحل أخرى من تكليف المقرر وليست مخرجات منفذة هنا.

لم يصل مع الملفات وصف مشكلة Stage 1 الخاص بالفريق. لذلك وثقنا نطاقًا تحليليًا مناسبًا للداتا المتاحة: تحليل المبيعات والربحية والمرتجعات في السوق الأمريكي بين 2012 و2015. لو مشكلة الفريق المعتمدة مختلفة، راجعوا ملاءمة الداتا معها قبل العرض النهائي.

## محتويات التسليم

- `data/source/Sample_Superstore_USA_original.xls`: نسخة محفوظة من ملف المصدر كما استلمناه.
- `data/processed/cleaned_sales.csv`: ملف نظيف على مستوى سطر المنتج في الطلب، مع customer_base_id وحالة المرتجع والمدير الإقليمي.
- `data/processed/data_quality_report.json`: نتائج فحص الجودة وأعداد السجلات في كل جدول.
- `etl/run_etl.py`: سكربت ETL للبيانات النظيفة ومستودع MySQL.
- `etl/load_sqlserver.py`: ينقل مستودع MySQL إلى نسخة SQL Server المحلية.
- `sql/sqlserver_schema.sql`: تعريف جداول Microsoft SQL Server.
- `database/superstore_dw_sqlserver_import.sql`: سكربت T-SQL كامل لإنشاء الجداول وتحميل البيانات.
- `etl/load_sqlserver.py`: ينسخ المستودع المحمل من MySQL إلى نسخة Microsoft SQL Server المحلية.
- `sql/sqlserver_schema.sql`: مخطط SQL Server.
- `database/superstore_dw_sqlserver_import.sql`: ملف T-SQL كامل لإنشاء جداول SQL Server وتحميل البيانات.
- `database/superstore_dw_dump.sql`: نسخة SQL قابلة للاستيراد من جداول ومستودع MySQL الحالي.
- قاعدة MySQL ونسخة SQL Server النشطة محفوظتان داخل مجلدي بيانات الخادمين، وليس داخل مجلد المشروع.
- `sql/schema.sql`: تعريف جداول MySQL والقيود والفهارس.
- `docs/schema.svg` و`docs/schema.png`: الرسم بصيغتي SVG الواضحة القابلة للتكبير وPNG للمعاينة والمشاركة.
- `TEAM_HANDOFF.md`: خطوات التشغيل والاستعلام ومشاركة العمل مع بقية الفريق.

## تشغيل سريع على Windows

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

السكربت يقرأ نسخة المصدر داخل `data/source`، ويعيد إنشاء CSV ثم يجهز قاعدة MySQL باسم `superstore_dw` ويحمّل جداولها. الخدمة المحلية MySQL80 يجب أن تكون شغالة، وحساب الاتصال يحتاج صلاحية إنشاء قاعدة البيانات والجداول والكتابة إليها. لا تحفظوا كلمة المرور في ملفات المشروع.

**حالة التحميل الحالية:** تم تحميل قاعدة `superstore_dw` والتحقق منها على MySQL 8.0.46. تحتوي على 9,994 سطر مبيعات و227 مرتجعًا، والعلاقات بين المبيعات والأبعاد سليمة. لا تُحفظ بيانات الاتصال في ملفات المشروع. ووضعت نسخة SQL في مجلد `database` لنقلها إلى أعضاء الفريق.

## نسخة Microsoft SQL Server وملف .bak

توجد نسخة محلية ثانية من نفس المستودع على SQL Server باسم `superstore_dw` (على الخادم `localhost`، دخول Windows). القاعدة الأساسية في سير المشروع ما زالت MySQL؛ نسخة SQL Server أُنشئت لتقدروا تعملوا منها Backup أصلي بصيغة `.bak` من SSMS. الملفات ذات امتداد `.sql.backup` نسخ نصية من السكربتات وليست Backup لقواعد البيانات.

لإعادة تحميل نسخة SQL Server من MySQL الحالي، شغّلوا `python etl\load_sqlserver.py` بعد ضبط `MYSQL_PASSWORD`. أو افتحوا `database/superstore_dw_sqlserver_import.sql` في SSMS ونفذوه؛ السكربت يعيد إنشاء جداول المستودع ويحمّلها.

لإنشاء الـbackup من SSMS: اتصلوا بـ`localhost` باستخدام Windows Authentication، ثم **Databases > superstore_dw > Tasks > Back Up...**. اختاروا **Full** و**Database**، ثم **Disk > Add** واكتبوا اسمًا مثل `superstore_dw.bak` في مجلد يستطيع حساب خدمة SQL Server الكتابة إليه. اضغطوا **OK**. هذا يخرج ملف SQL Server أصليًا يمكن استعادته من SSMS.

## تعريف البيانات والنموذج

**مستوى تفاصيل FactSales (grain):** صف واحد لكل سطر منتج في ورقة Orders. المفتاح الأصلي الفريد `Row ID` محفوظ باسم `source_row_id`. المقاييس: Sales وQuantity وDiscount وProfit وShipping Cost. حالة المرتجع تتكرر على أسطر الطلب المرتجع؛ استخدم عدد `Order ID` المميز أو `FactReturns` عند حساب عدد الطلبات المرتجعة، ولا تجمع `is_returned` كأنه عدد طلبات.

**FactReturns:** صف واحد لكل Order ID مرتجع في ورقة Returns (227 صفًا). تاريخ المرتجع غير موجود في المصدر، لذلك لم نخترع تاريخًا.

**تصنيف النموذج:** Snowflake Schema مع Fact Constellation (Galaxy). `dim_geography` يرتبط بـ`dim_region`، و`dim_region` بعد مشترك بين `fact_sales` و`fact_returns`. يحتفظ `fact_sales.region_key` بعلاقة مباشرة إلى `dim_region` لتوحيد التجميع الإقليمي بين جدولي الوقائع وتسهيل التصفية المباشرة.

**الأبعاد:**

- `dim_date`: تقويم يومي متصل من 2012-01-01 إلى 2016-12-31 (1,827 يومًا)، وتُستخدم مفاتيحه لتاريخ الطلب والشحن.
- `dim_customer`: Customer ID الأصلي، و`customer_base_id` المحسوب بإزالة آخر 4 أحرف من الـID، والاسم والقطاع. يحتوي المصدر على 2,501 Customer ID و793 customer_base_id مميزًا. المصدر لا يشرح معنى اللاحقة؛ لذلك اعتبروا 793 عدد مجموعات استدلالية، لا عدد أشخاص مثبتًا من المصدر.
- `dim_product`: المنتج والفئة والفئة الفرعية.
- `dim_geography`: البلد والولاية والمدينة والرمز البريدي، مرتبط بالمنطقة.
- `dim_region`: المنطقة والمدير الإقليمي.
- `dim_ship_mode`: طريقة الشحن.
- `dim_order_priority`: أولوية الطلب.

راجع الرسم في [docs/schema.png](docs/schema.png) أو [نسخة SVG](docs/schema.svg)، ومخطط MySQL في [sql/schema.sql](sql/schema.sql).

## قواعد التنظيف والجودة

- توحيد أسماء الأعمدة إلى snake_case، وإزالة المسافات الطرفية من الحقول النصية، وتحويل التواريخ إلى ISO (`YYYY-MM-DD`) والرموز البريدية إلى نص من خمسة أرقام عندما تكون رقمية.
- سياسة القيم الناقصة: الحقول الإلزامية الناقصة أو غير الصالحة توقف ETL مع تحديد الحقل؛ لا تُخترع بدائل. Postal Code اختياري ويظل NULL عند غيابه. المصدر الحالي لا يحتوي Missing Values في الأوراق الثلاث.
- لا توجد صفوف كاملة مكررة أو `Row ID` مكرر. تكرار `Order ID` في Orders متوقع لأنه يمثل عدة منتجات ضمن الطلب نفسه؛ لم يُحذف.
- تحقق السكربت من عدم وجود شحن قبل تاريخ الطلب، ومبيعات سالبة أو كمية غير موجبة، ومن سلامة المفاتيح الخارجية بعد التحميل.
- هناك 11 طلبًا لها أسطر موزعة على أكثر من منطقة في المصدر. احتفظنا بمنطقة كل سطر كما جاءت في Orders.
- مرتجع واحد من 227 يحمل منطقة مختلفة عن أغلبية أسطر الطلب. في `fact_returns.region_key` استُخدمت منطقة أغلبية أسطر الطلب، مع الاحتفاظ بالمنطقة الأصلية في `source_region`، وتوثيق رقم الطلب في تقرير الجودة.

التقرير الحالي يعرض أعداد التحميل والتحقق من العلاقات، وعدد أيام التقويم ومجموعات العملاء المستنتجة. السكربت مقسم بوضوح إلى `extract()` و`transform()` و`load()`.

## حدود البيانات

الفترة من 2012-01-04 إلى 2015-12-31. كل الصفوف من الولايات المتحدة (`Country = United States`, `Market = USCA`). لا يوجد تاريخ للمرتجع ولا تكلفة بضاعة/مخزون منفصلة؛ لذلك الربح الموثق في المصدر هو المقياس الربحي المتاح، ولا يمكن تحليل زمن إرجاع المنتج من هذه البيانات.
=======
# Retail Sales, Profit, and Returns Analysis

An educational business intelligence project using the Tableau Sample Superstore (USA) dataset to explore sales performance, profitability, discounting, and returned orders.

## Business Problem

High sales do not always translate into high profit. Discounts, product and regional performance, and returned orders can all affect a retailer's results. This project analyzes the Superstore data to identify where sales and profit are strongest, where profitability is weak or negative, how discounts relate to profit, and how returned orders vary across regions and categories.

## Project Objectives

- Measure sales performance and identify trends over time.
- Compare profitability across products, categories, sub-categories, regions, and customer segments.
- Examine the relationship between discounts and profit.
- Compare returned-order patterns across regions and categories.
- Build dashboards and provide data-informed recommendations.

## Key Performance Indicators

| KPI | Definition |
| --- | --- |
| Total Sales | Sum of sales |
| Total Profit | Sum of profit |
| Profit Margin | Total profit divided by total sales, multiplied by 100 |
| Total Orders | Distinct count of order IDs |
| Average Order Value | Total sales divided by total orders |
| Total Quantity Sold | Sum of quantity |
| Returned Orders | Distinct count of returned order IDs |
| Order Return Rate | Returned orders divided by total orders, multiplied by 100 |
| Average Discount | Average discount |

## Dataset

The repository includes the raw Sample Superstore (USA) workbook:

- `Sample+-+Superstore+(USA) - RAW DATA.xls`

The project brief describes the dataset as a fictional retail business case study. The returns data identifies returned orders by Order ID; it does not provide return reasons or exact returned quantities and values.

## Analysis Scope and Limitations

- Returned-order counts and rates can be analyzed, but the dataset does not explain why orders were returned or quantify the exact financial cost of returns.
- Market return statistics in the project brief describe the U.S. retail market and should not be presented as findings from this dataset.
- The dataset is fictional and is used for academic analysis.

## Tools

*To be documented as the analysis and dashboard work is completed.*

## Project Status

Initial project setup. Analysis, visualizations, and findings will be added as they are completed.
>>>>>>> 0076b1d94d914d37706056d7fa954c810f4408a2
