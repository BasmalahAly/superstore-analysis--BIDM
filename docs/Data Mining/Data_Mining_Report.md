# Suitable Data Mining Techniques

## Project fit and scope

This analysis applies three techniques suited to the available Superstore fields: customer clustering, loss-making line classification, and association rule mining. The data contains 2,501 customer profiles, 9,994 product lines, and 4,998 order baskets. Product names are catalog labels rather than customer feedback, so text mining would not answer a useful project question. Returns are only 4.5% of orders and Stage 4 found no meaningful signal in the recorded attributes; the primary classifier therefore targets line profitability, while return prediction is not presented as a strong use case.

## 1. Customer segmentation with K-means

K-means was fitted to standardized customer behavior and value features, excluding customer identifiers and segment one-hot fields. Candidate cluster counts were k=2–6; each used eight random starts, and the preferred k was selected by the highest silhouette score from a reproducible 500-customer sample (seed 42). Inertia measures within-cluster squared distance; silhouette measures cohesion versus separation (higher is better).

Selected k: **3**. The selection table is in `data/mining/customer_cluster_model_selection.csv`; customer labels and interpretable raw-unit summaries are in `data/mining/customer_cluster_assignments.csv` and `customer_cluster_profiles.csv`.

| k | Inertia | Sample silhouette | Smallest cluster | Largest cluster |
|---:|---:|---:|---:|---:|
| 2 | 33,948.9 | 0.1888 | 1,205 | 1,296 |
| 3 | 29,015.0 | 0.2126 | 393 | 1,104 |
| 4 | 26,480.1 | 0.1720 | 364 | 859 |
| 5 | 24,603.2 | 0.1948 | 278 | 755 |
| 6 | 22,976.4 | 0.1841 | 91 | 681 |

Cluster profiles report customer count, spend, profit, order frequency, discounting, returns, recency, and category mix. In this run, cluster 0 is the larger, more frequent and profitable customer group; cluster 1 is the lowest-spend, low-frequency group with a relatively high margin; cluster 2 is the smaller discount-heavy group with negative average profit and margin. These are descriptive names, not ranked customer value labels.

| Cluster | Customers | Avg. orders | Avg. sales (USD) | Avg. profit (USD) | Avg. discount | Avg. return rate |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1,104 (44.1%) | 2.79 | $1,582.29 | $275.65 | 12.4% | 5.1% |
| 1 | 1,004 (40.1%) | 1.30 | $303.38 | $68.84 | 9.7% | 4.1% |
| 2 | 393 (15.7%) | 1.60 | $625.33 | $-221.46 | 43.4% | 3.6% |

Cluster labels are arbitrary and can permute if the data or initialization changes; compare profile values rather than the numeric IDs.

## 2. Loss-making line classification

The target is `is_loss_making` (profit < 0), a practical early warning problem for pricing and product review. A balanced, L2-regularized logistic regression uses line/order context and excludes `profit`, `profit_margin`, IDs, and the repeated return flag to prevent direct target leakage. Train and test sets are split by `order_id` (80/20, seed 42), so product lines from one order cannot occur on both sides. Metrics are computed on the held-out test set at a fixed 0.50 threshold; PR-AUC is emphasized because the loss class is a minority.

| Metric | Held-out result |
|---|---:|
| Accuracy | 0.9115 |
| Precision | 0.7248 |
| Recall | 0.9082 |
| F1 | 0.8062 |
| Balanced accuracy | 0.9103 |
| ROC-AUC | 0.9767 |
| Average precision (PR-AUC) | 0.9325 |

Test set: 1,989 lines across 1,000 orders; loss prevalence 20.3%. The majority-class baseline accuracy is 0.7974; the model's 0.9115 accuracy should be read alongside its recall and precision. Confusion counts (TP/FP/FN/TN): 366/139/37/1447.

Largest standardized logistic-regression coefficients:

| Feature | Coefficient | Direction |
|---|---:|---|
| discount_z | 1.614 | Higher estimated loss odds |
| high_discount | 0.780 | Higher estimated loss odds |
| sub_category_Storage | 0.580 | Higher estimated loss odds |
| sub_category_Paper | -0.348 | Lower estimated loss odds |
| sub_category_Accessories | 0.273 | Higher estimated loss odds |
| sub_category_Art | -0.272 | Lower estimated loss odds |
| category_Office Supplies | -0.253 | Lower estimated loss odds |
| sub_category_Supplies | 0.250 | Higher estimated loss odds |

Discount and high-discount indicators are among the strongest positive predictors, consistent with the exploratory analysis. Coefficients describe the fitted model conditional on included features; they do not establish that changing a discount alone causes a loss. Full coefficients are in `data/mining/loss_classification_coefficients.csv`. A false negative can hide a loss, while a false positive sends a profitable line for review.

## 3. Sub-category association rules

Each of 4,998 orders is a basket of sub-categories. Product-level baskets would be sparse, so rules use 17 sub-categories. The search evaluated one-item-to-one-item and two-item-to-one-item rules. A rule is retained when it occurs in at least 20 orders, confidence is at least 0.20, and lift is greater than 1.0. Support measures prevalence, confidence estimates the consequent rate given the antecedent, and lift compares that rate with the consequent's baseline rate; lift above 1 indicates positive co-occurrence.

Orders containing at least two sub-categories: 2,355 (47.1%). Rules evaluated: 2,021; retained under the stated thresholds: 129.

Top retained rules:

| If basket contains | Then also contains | Orders | Support | Confidence | Lift |
|---|---|---:|---:|---:|---:|
| Appliances + Storage | Binders | 28 | 0.006 | 0.538 | 2.053 |
| Labels + Paper | Storage | 24 | 0.005 | 0.312 | 2.026 |
| Chairs + Phones | Art | 25 | 0.005 | 0.281 | 1.964 |
| Art + Chairs | Phones | 25 | 0.005 | 0.312 | 1.919 |
| Art + Storage | Chairs | 21 | 0.004 | 0.219 | 1.905 |
| Art + Furnishings | Chairs | 21 | 0.004 | 0.210 | 1.829 |
| Phones + Storage | Furnishings | 37 | 0.007 | 0.314 | 1.814 |
| Chairs + Storage | Art | 21 | 0.004 | 0.259 | 1.812 |
| Fasteners + Storage | Binders | 27 | 0.005 | 0.474 | 1.806 |
| Art + Phones | Chairs | 25 | 0.005 | 0.207 | 1.799 |

Full retained rules are in `data/mining/subcategory_association_rules.csv`. Co-occurrence can inform merchandising hypotheses but does not show that bundling will cause incremental sales.

## Validation and limitations

- Customer segmentation quality is assessed by inertia and silhouette; segment usefulness still needs business review against the raw-unit profiles.
- The classifier is evaluated out of sample with precision, recall, F1, balanced accuracy, ROC-AUC, and average precision (PR-AUC). The 0.50 threshold is a transparent starting point, not an optimized operational cutoff.
- Association rules are judged by support, confidence, and lift; small-sample rules are excluded by a 20-order minimum.
- Source data describes a fictional US retail case and contains no customer comments, return reasons, or returned item values. Findings are descriptive and should not be generalized to the Egyptian market or interpreted causally.
- Rerun with `python notebooks/data_mining.py <repository-path>` after the feature CSVs are regenerated.
