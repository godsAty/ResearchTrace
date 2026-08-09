"""Scikit-learn classification example for ResearchTrace.

Uses the Iris dataset (built-in, no download needed).
Trains a small classifier, outputs metrics, saves confusion matrix image.

Usage:
    rtrace run -- python examples/sklearn-classification/train.py --model rf --n_estimators 100
"""
import argparse
import json
from pathlib import Path

from sklearn.datasets import load_iris
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
import numpy as np


def main():
    parser = argparse.ArgumentParser(description="Sklearn classification example")
    parser.add_argument("--model", choices=["rf", "gb"], default="rf", help="Model type")
    parser.add_argument("--n_estimators", type=int, default=100, help="Number of estimators")
    parser.add_argument("--max_depth", type=int, default=5, help="Max tree depth")
    parser.add_argument("--test_size", type=float, default=0.3, help="Test split ratio")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    # Load data
    iris = load_iris()
    X_train, X_test, y_train, y_test = train_test_split(
        iris.data, iris.target, test_size=args.test_size, random_state=args.seed
    )

    # Train model
    if args.model == "rf":
        model = RandomForestClassifier(
            n_estimators=args.n_estimators, max_depth=args.max_depth, random_state=args.seed
        )
    else:
        model = GradientBoostingClassifier(
            n_estimators=args.n_estimators, max_depth=args.max_depth, random_state=args.seed
        )

    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    # Compute metrics
    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="weighted")

    # Emit RTRACE_METRIC protocol
    print(f'RTRACE_METRIC {{"name":"accuracy","value":{accuracy:.4f},"step":1,"unit":"ratio"}}')
    print(f'RTRACE_METRIC {{"name":"f1_score","value":{f1:.4f},"step":1,"unit":"ratio"}}')
    print(f'RTRACE_METRIC {{"name":"train_size","value":{len(X_train)},"step":1}}')
    print(f'RTRACE_METRIC {{"name":"test_size","value":{len(X_test)},"step":1}}')
    print(f'RTRACE_METRIC {{"name":"n_estimators","value":{args.n_estimators},"step":1}}')

    # Save metrics JSON
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    metrics = {
        "accuracy": accuracy,
        "f1_score": f1,
        "train_size": len(X_train),
        "test_size": len(X_test),
        "model": args.model,
        "n_estimators": args.n_estimators,
        "max_depth": args.max_depth,
        "seed": args.seed,
    }
    with open(output_dir / "metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    # Save confusion matrix image
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        cm = confusion_matrix(y_test, y_pred)
        fig, ax = plt.subplots(figsize=(6, 5))
        im = ax.imshow(cm, cmap="Blues")
        ax.set_xticks(range(3))
        ax.set_yticks(range(3))
        ax.set_xticklabels(iris.target_names)
        ax.set_yticklabels(iris.target_names)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
        ax.set_title(f"Confusion Matrix (Accuracy: {accuracy:.2%})")
        for i in range(3):
            for j in range(3):
                ax.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=14)
        fig.colorbar(im)
        fig.savefig(output_dir / "confusion_matrix.png", dpi=100, bbox_inches="tight")
        plt.close(fig)
        print(f"Confusion matrix saved to {output_dir / 'confusion_matrix.png'}")
    except ImportError:
        print("matplotlib not available, skipping confusion matrix plot")

    print(f"\nAccuracy: {accuracy:.4f}")
    print(f"F1 Score: {f1:.4f}")
    print(f"\nClassification Report:\n{classification_report(y_test, y_pred, target_names=iris.target_names)}")


if __name__ == "__main__":
    main()
