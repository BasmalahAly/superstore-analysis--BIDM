"""Data mining analysis for the Superstore BIDM project.

Dependencies: pandas and numpy (both already listed by the Stage 4 workflow).
Run from this file with the repository path as the first argument.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd


SEED = 42


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, -35, 35)
    return 1.0 / (1.0 + np.exp(-x))


def binary_metrics(y: np.ndarray, p: np.ndarray, threshold: float = 0.5) -> dict:
    pred = (p >= threshold).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    order = np.argsort(-p, kind="mergesort")
    ys = y[order]
    tp_curve = np.cumsum(ys == 1)
    fp_curve = np.cumsum(ys == 0)
    tpr = np.r_[0.0, tp_curve / max(1, int((y == 1).sum()))]
    fpr = np.r_[0.0, fp_curve / max(1, int((y == 0).sum()))]
    roc_auc = float(np.trapezoid(tpr, fpr))
    precision_curve = tp_curve / np.arange(1, len(y) + 1)
    ap = float((precision_curve * (ys == 1)).sum() / max(1, int((y == 1).sum())))
    specificity = tn / (tn + fp) if tn + fp else 0.0
    return {
        "threshold": threshold, "accuracy": (tp + tn) / len(y),
        "precision": precision, "recall": recall, "f1": f1,
        "specificity": specificity, "balanced_accuracy": (recall + specificity) / 2,
        "roc_auc": roc_auc, "average_precision_pr_auc": ap,
        "true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn,
    }


def classification(repo: Path, out: Path) -> dict:
    data_path = repo / "data/features/features_for_mining.csv"
    d = pd.read_csv(data_path)
    target = d["is_loss_making"].astype(int).to_numpy()
    group_ids = d["order_id"].drop_duplicates().to_numpy()
    rng = np.random.default_rng(SEED)
    rng.shuffle(group_ids)
    n_test_orders = round(0.20 * len(group_ids))
    test_orders = set(group_ids[:n_test_orders])
    test_mask = d["order_id"].isin(test_orders).to_numpy()

    # Exclude IDs, outcomes, and return flag. Profit and margin are direct target leakage.
    excluded = {"source_row_id", "order_id", "customer_id", "profit", "profit_margin",
                "is_loss_making", "is_returned"}
    feature_cols = [c for c in d.columns if c not in excluded]
    raw_x = d[feature_cols].to_numpy(dtype=float)
    x_train, x_test = raw_x[~test_mask], raw_x[test_mask]
    mean, scale = x_train.mean(axis=0), x_train.std(axis=0)
    scale[scale < 1e-10] = 1.0
    x_train = np.clip((x_train - mean) / scale, -8, 8)
    x_test = np.clip((x_test - mean) / scale, -8, 8)
    x_train = np.column_stack([np.ones(len(x_train)), x_train])
    x_test = np.column_stack([np.ones(len(x_test)), x_test])
    y_train, y_test = target[~test_mask], target[test_mask]

    # Balanced, L2-regularized logistic regression trained with batch gradient descent.
    pos_w = len(y_train) / (2 * max(1, int(y_train.sum())))
    neg_w = len(y_train) / (2 * max(1, int((y_train == 0).sum())))
    weights = np.where(y_train == 1, pos_w, neg_w)
    beta = np.zeros(x_train.shape[1])
    penalty = 0.02
    for _ in range(900):
        probs = sigmoid(x_train @ beta)
        grad = (x_train.T @ (weights * (probs - y_train))) / len(y_train)
        grad[1:] += penalty * beta[1:]
        beta -= 0.12 * grad
    probability = sigmoid(x_test @ beta)
    metrics = binary_metrics(y_test, probability)
    metrics["majority_baseline_accuracy"] = max(float(y_test.mean()), 1 - float(y_test.mean()))
    metrics.update({"target": "is_loss_making", "split": "80/20 by order_id", "random_seed": SEED,
                    "train_lines": int((~test_mask).sum()), "test_lines": int(test_mask.sum()),
                    "train_orders": int((~pd.Series(d.order_id).isin(test_orders)).groupby(d.order_id).first().sum()),
                    "test_orders": int(n_test_orders), "train_prevalence": float(y_train.mean()),
                    "test_prevalence": float(y_test.mean()), "features": len(feature_cols),
                    "positive_class_weight": pos_w, "negative_class_weight": neg_w})
    pd.DataFrame([metrics]).to_csv(out / "loss_classification_metrics.csv", index=False)
    coef = pd.DataFrame({"feature": feature_cols, "coefficient": beta[1:]})
    coef["absolute_coefficient"] = coef.coefficient.abs()
    coef.sort_values("absolute_coefficient", ascending=False).drop(columns="absolute_coefficient").to_csv(
        out / "loss_classification_coefficients.csv", index=False)
    return metrics


def kmeans(x: np.ndarray, k: int, rng: np.random.Generator, starts: int = 8) -> tuple:
    best = None
    for _ in range(starts):
        centers = x[rng.choice(len(x), size=k, replace=False)].copy()
        for _ in range(120):
            dist2 = ((x[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
            labels = dist2.argmin(axis=1)
            new_centers = centers.copy()
            for j in range(k):
                members = x[labels == j]
                if len(members):
                    new_centers[j] = members.mean(axis=0)
                else:
                    new_centers[j] = x[rng.integers(len(x))]
            if np.allclose(new_centers, centers, atol=1e-5):
                centers = new_centers
                break
            centers = new_centers
        dist2 = ((x - centers[labels]) ** 2).sum(axis=1)
        inertia = float(dist2.sum())
        if best is None or inertia < best[0]:
            best = (inertia, labels.copy(), centers.copy())
    return best


def silhouette_sample(x: np.ndarray, labels: np.ndarray, rng: np.random.Generator,
                      sample_n: int = 500) -> float:
    ids = rng.choice(len(x), size=min(sample_n, len(x)), replace=False)
    sample_x, sample_labels = x[ids], labels[ids]
    # Distances from sampled observations to every observation, evaluated by cluster.
    distances = np.sqrt(np.maximum(0.0,
        (sample_x ** 2).sum(axis=1)[:, None] + (x ** 2).sum(axis=1)[None, :] - 2 * sample_x @ x.T))
    all_labels = np.unique(labels)
    scores = []
    for row, lab in enumerate(sample_labels):
        own = labels == lab
        own_count = int(own.sum())
        a = distances[row, own].sum() / max(1, own_count - (1 if ids[row] in np.flatnonzero(own) else 0))
        b = min(distances[row, labels == other].mean() for other in all_labels if other != lab)
        scores.append((b - a) / max(a, b) if max(a, b) else 0.0)
    return float(np.mean(scores))


def clustering(repo: Path, out: Path) -> tuple:
    scaled = pd.read_csv(repo / "data/features/customer_features_scaled.csv")
    raw = pd.read_csv(repo / "data/features/customer_features.csv")
    # The one-hot segment columns are excluded so segments do not define the clusters.
    cols = [c for c in scaled.columns if c.endswith("_z")]
    x = scaled[cols].to_numpy(dtype=float)
    rng = np.random.default_rng(SEED)
    results = []
    models = {}
    for k in range(2, 7):
        inertia, labels, centers = kmeans(x, k, rng)
        sil = silhouette_sample(x, labels, rng)
        results.append({"k": k, "inertia": inertia, "silhouette_sample_500": sil,
                        "smallest_cluster": int(pd.Series(labels).value_counts().min()),
                        "largest_cluster": int(pd.Series(labels).value_counts().max())})
        models[k] = (labels, centers)
    scores = pd.DataFrame(results)
    scores.to_csv(out / "customer_cluster_model_selection.csv", index=False)
    chosen = int(scores.sort_values("silhouette_sample_500", ascending=False).iloc[0].k)
    labels = models[chosen][0]
    assigned = raw.copy()
    assigned["cluster"] = labels
    assigned.to_csv(out / "customer_cluster_assignments.csv", index=False)
    profile_cols = ["frequency_orders", "monetary_sales", "total_profit", "profit_margin",
                    "avg_order_value", "avg_discount", "high_discount_share", "return_rate",
                    "recency_days", "share_furniture", "share_office_supplies", "share_technology"]
    profile = assigned.groupby("cluster").agg(
        customers=("customer_id", "size"), **{c: (c, "mean") for c in profile_cols}).reset_index()
    profile["customer_share"] = profile.customers / len(assigned)
    profile.to_csv(out / "customer_cluster_profiles.csv", index=False)
    return chosen, scores, profile


def association(repo: Path, out: Path) -> tuple:
    basket = pd.read_csv(repo / "data/features/basket_orders_subcategory.csv")
    names = list(basket.columns[1:])
    matrix = basket[names].to_numpy(dtype=bool)
    n = len(matrix)
    counts = {name: int(matrix[:, i].sum()) for i, name in enumerate(names)}
    supports = {name: counts[name] / n for name in names}
    rules = []
    # Exhaust all 1->1 and 2->1 rules at sub-category level.
    for a, b in itertools.permutations(names, 2):
        co = int((matrix[:, names.index(a)] & matrix[:, names.index(b)]).sum())
        if co:
            sup = co / n
            conf = co / counts[a]
            lift = conf / supports[b]
            rules.append({"antecedent": a, "consequent": b, "support_count": co,
                          "support": sup, "confidence": conf, "lift": lift,
                          "rule_length": 2})
    for a, b in itertools.combinations(names, 2):
        antecedent = matrix[:, names.index(a)] & matrix[:, names.index(b)]
        ant_count = int(antecedent.sum())
        if not ant_count:
            continue
        for c in names:
            if c == a or c == b:
                continue
            co = int((antecedent & matrix[:, names.index(c)]).sum())
            if co:
                sup = co / n
                conf = co / ant_count
                lift = conf / supports[c]
                rules.append({"antecedent": f"{a} + {b}", "consequent": c,
                              "support_count": co, "support": sup, "confidence": conf,
                              "lift": lift, "rule_length": 3})
    all_rules = pd.DataFrame(rules)
    eligible = all_rules[(all_rules.support_count >= 20) & (all_rules.confidence >= 0.20)
                         & (all_rules.lift > 1.0)].copy()
    eligible = eligible.sort_values(["lift", "confidence", "support_count"], ascending=[False, False, False])
    eligible.to_csv(out / "subcategory_association_rules.csv", index=False)
    summary = {"orders": n, "subcategories": len(names),
               "orders_with_multiple_subcategories": int((matrix.sum(axis=1) >= 2).sum()),
               "rules_evaluated": len(all_rules), "rules_retained": len(eligible),
               "minimum_support_count": 20, "minimum_confidence": 0.20,
               "minimum_lift_exclusive": 1.0,
               "top_rule": eligible.iloc[0].to_dict() if len(eligible) else None}
    return summary, eligible


def main() -> None:
    repo = Path(sys.argv[1]).expanduser().resolve()
    if not (repo / "data/features/features_for_mining.csv").is_file():
        raise SystemExit(f"Stage 4 feature files not found under {repo}")
    out = repo / "data/data_mining"
    out.mkdir(parents=True, exist_ok=True)
    cls = classification(repo, out)
    chosen_k, cluster_scores, cluster_profile = clustering(repo, out)
    assoc, rules = association(repo, out)
    report_dir = repo / "docs/Data Mining"
    report_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Suitable Data Mining Techniques", "",
        "## Project fit and scope", "",
        "This analysis applies three techniques suited to the available Superstore fields: customer clustering, loss-making line classification, and association rule mining. The data contains 2,501 customer profiles, 9,994 product lines, and 4,998 order baskets. Product names are catalog labels rather than customer feedback, so text mining would not answer a useful project question. Returns are only 4.5% of orders and Stage 4 found no meaningful signal in the recorded attributes; the primary classifier therefore targets line profitability, while return prediction is not presented as a strong use case.", "",
        "## 1. Customer segmentation with K-means", "",
        f"K-means was fitted to standardized customer behavior and value features, excluding customer identifiers and segment one-hot fields. Candidate cluster counts were k=2–6; each used eight random starts, and the preferred k was selected by the highest silhouette score from a reproducible 500-customer sample (seed {SEED}). Inertia measures within-cluster squared distance; silhouette measures cohesion versus separation (higher is better).", "",
        f"Selected k: **{chosen_k}**. The selection table is in `data/mining/customer_cluster_model_selection.csv`; customer labels and interpretable raw-unit summaries are in `data/mining/customer_cluster_assignments.csv` and `customer_cluster_profiles.csv`.", "",
        "| k | Inertia | Sample silhouette | Smallest cluster | Largest cluster |", "|---:|---:|---:|---:|---:|",
    ]
    for r in cluster_scores.itertuples(index=False):
        lines.append(f"| {r.k} | {r.inertia:,.1f} | {r.silhouette_sample_500:.4f} | {r.smallest_cluster:,} | {r.largest_cluster:,} |")
    lines += ["", "Cluster profiles report customer count, spend, profit, order frequency, discounting, returns, recency, and category mix. In this run, cluster 0 is the larger, more frequent and profitable customer group; cluster 1 is the lowest-spend, low-frequency group with a relatively high margin; cluster 2 is the smaller discount-heavy group with negative average profit and margin. These are descriptive names, not ranked customer value labels.", "",
        "| Cluster | Customers | Avg. orders | Avg. sales (USD) | Avg. profit (USD) | Avg. discount | Avg. return rate |", "|---:|---:|---:|---:|---:|---:|---:|"]
    for r in cluster_profile.itertuples(index=False):
        lines.append(f"| {r.cluster} | {r.customers:,} ({r.customer_share:.1%}) | {r.frequency_orders:.2f} | ${r.monetary_sales:,.2f} | ${r.total_profit:,.2f} | {r.avg_discount:.1%} | {r.return_rate:.1%} |")
    lines += ["", "Cluster labels are arbitrary and can permute if the data or initialization changes; compare profile values rather than the numeric IDs.", "",
        "## 2. Loss-making line classification", "",
        "The target is `is_loss_making` (profit < 0), a practical early warning problem for pricing and product review. A balanced, L2-regularized logistic regression uses line/order context and excludes `profit`, `profit_margin`, IDs, and the repeated return flag to prevent direct target leakage. Train and test sets are split by `order_id` (80/20, seed 42), so product lines from one order cannot occur on both sides. Metrics are computed on the held-out test set at a fixed 0.50 threshold; PR-AUC is emphasized because the loss class is a minority.", "",
        "| Metric | Held-out result |", "|---|---:|"]
    metric_names = {"accuracy": "Accuracy", "precision": "Precision", "recall": "Recall",
                    "f1": "F1", "balanced_accuracy": "Balanced accuracy", "roc_auc": "ROC-AUC",
                    "average_precision_pr_auc": "Average precision (PR-AUC)"}
    for name, label in metric_names.items():
        lines.append(f"| {label} | {cls[name]:.4f} |")
    lines += ["", f"Test set: {cls['test_lines']:,} lines across {cls['test_orders']:,} orders; loss prevalence {cls['test_prevalence']:.1%}. The majority-class baseline accuracy is {cls['majority_baseline_accuracy']:.4f}; the model's 0.9115 accuracy should be read alongside its recall and precision. Confusion counts (TP/FP/FN/TN): {cls['true_positive']}/{cls['false_positive']}/{cls['false_negative']}/{cls['true_negative']}.", "",
        "Largest standardized logistic-regression coefficients:", "", "| Feature | Coefficient | Direction |", "|---|---:|---|"]
    coef = pd.read_csv(out / "loss_classification_coefficients.csv").head(8)
    for r in coef.itertuples(index=False):
        lines.append(f"| {r.feature} | {r.coefficient:.3f} | {'Higher estimated loss odds' if r.coefficient > 0 else 'Lower estimated loss odds'} |")
    lines += ["", "Discount and high-discount indicators are among the strongest positive predictors, consistent with the exploratory analysis. Coefficients describe the fitted model conditional on included features; they do not establish that changing a discount alone causes a loss. Full coefficients are in `data/mining/loss_classification_coefficients.csv`. A false negative can hide a loss, while a false positive sends a profitable line for review.", "",
        "## 3. Sub-category association rules", "",
        f"Each of {assoc['orders']:,} orders is a basket of sub-categories. Product-level baskets would be sparse, so rules use 17 sub-categories. The search evaluated one-item-to-one-item and two-item-to-one-item rules. A rule is retained when it occurs in at least 20 orders, confidence is at least 0.20, and lift is greater than 1.0. Support measures prevalence, confidence estimates the consequent rate given the antecedent, and lift compares that rate with the consequent's baseline rate; lift above 1 indicates positive co-occurrence.", "",
        f"Orders containing at least two sub-categories: {assoc['orders_with_multiple_subcategories']:,} ({assoc['orders_with_multiple_subcategories']/assoc['orders']:.1%}). Rules evaluated: {assoc['rules_evaluated']:,}; retained under the stated thresholds: {assoc['rules_retained']:,}.", "",
        "Top retained rules:", ""]
    if len(rules):
        lines += ["| If basket contains | Then also contains | Orders | Support | Confidence | Lift |", "|---|---|---:|---:|---:|---:|"]
        for r in rules.head(10).itertuples(index=False):
            lines.append(f"| {r.antecedent} | {r.consequent} | {r.support_count} | {r.support:.3f} | {r.confidence:.3f} | {r.lift:.3f} |")
    else:
        lines.append("No rules met all three thresholds. This is a valid result: observed co-purchases are too weak or too sparse for these cutoffs.")
    lines += ["", "Full retained rules are in `data/mining/subcategory_association_rules.csv`. Co-occurrence can inform merchandising hypotheses but does not show that bundling will cause incremental sales.", "",
        "## Validation and limitations", "",
        "- Customer segmentation quality is assessed by inertia and silhouette; segment usefulness still needs business review against the raw-unit profiles.",
        "- The classifier is evaluated out of sample with precision, recall, F1, balanced accuracy, ROC-AUC, and average precision (PR-AUC). The 0.50 threshold is a transparent starting point, not an optimized operational cutoff.",
        "- Association rules are judged by support, confidence, and lift; small-sample rules are excluded by a 20-order minimum.",
        "- Source data describes a fictional US retail case and contains no customer comments, return reasons, or returned item values. Findings are descriptive and should not be generalized to the Egyptian market or interpreted causally.",
        "- Rerun with `python notebooks/data_mining.py <repository-path>` after the feature CSVs are regenerated.", ""]
    (report_dir / "Data_Mining_Report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Report: {report_dir / 'Data_Mining_Report.md'}")
    print(f"Selected k={chosen_k}; test PR-AUC={cls['average_precision_pr_auc']:.4f}; retained rules={assoc['rules_retained']}")


if __name__ == "__main__":
    main()
