"""임시 실험: X에 사료형태(1 = 건식, 0 = 그 외)를 더해 5개로 모델링하고, 4개일 때와 비교한다.

본 모델링(modeling/01~03)과 같은 데이터, 같은 fold 분할(같은 배합 묶음, 시드 42), 같은 중첩 교차검증,
같은 하이퍼파라미터 후보를 쓰고 X만 바꾼다. 결과는 이 폴더에만 저장한다.

실행: python project/_tmp_food_form_experiment/run_experiment.py
"""
import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "modeling"))
from common import LABELS, RESULT_DIR, SEED, X_COLS, load_data, nested_cv, summarize  # noqa: E402

MODELS = {
    "로지스틱 회귀": ({"C": [0.01, 0.1, 1, 10]},
                lambda p, y: make_pipeline(StandardScaler(), LogisticRegression(
                    C=p["C"], class_weight="balanced", max_iter=2000))),
    "랜덤 포레스트": ({"max_depth": [None, 5, 10], "min_samples_leaf": [1, 5, 10]},
                lambda p, y: RandomForestClassifier(
                    n_estimators=500, max_depth=p["max_depth"], min_samples_leaf=p["min_samples_leaf"],
                    class_weight="balanced", random_state=SEED, n_jobs=-1)),
    "XGBoost": ({"max_depth": [2, 3, 4], "learning_rate": [0.05, 0.1]},
                lambda p, y: XGBClassifier(
                    n_estimators=300, max_depth=p["max_depth"], learning_rate=p["learning_rate"],
                    scale_pos_weight=(len(y) - y.sum()) / y.sum(), subsample=0.8, eval_metric="logloss",
                    random_state=SEED, n_jobs=-1, verbosity=0)),
}
SOURCES = {"로지스틱 회귀": "01_logistic_regression", "랜덤 포레스트": "02_random_forest", "XGBoost": "03_xgboost"}


def main():
    df, _, groups = load_data()                      # 같은 배합 그룹은 성분 4개 기준 그대로 (분할을 본 모델링과 같게)
    X5 = df[X_COLS + ["사료형태"]].to_numpy()
    rows = []
    for name, (grid, make) in MODELS.items():
        for label in LABELS:
            y = df[f"is_{label}"].to_numpy()
            p, pred, fold_df, _ = nested_cv(make, grid, X5, y, groups)
            rows.append({"모델": name, **summarize(label, y, p, pred, fold_df)})
            print(f"{name} · {label}: 완료", flush=True)
    five = pd.DataFrame(rows)
    five.to_csv(HERE / "metrics_5_inputs.csv", index=False, encoding="utf-8-sig")

    four = pd.concat([pd.read_csv(RESULT_DIR / d / "metrics_by_label.csv", encoding="utf-8-sig").assign(모델=m)
                      for m, d in SOURCES.items()], ignore_index=True)
    metrics = ["ROC-AUC", "정규화 PR-AUC", "정밀도", "재현율", "F1"]
    comp = four.set_index(["라벨", "모델"])[metrics].join(
        five.set_index(["라벨", "모델"])[metrics], lsuffix=" (4개)", rsuffix=" (5개)")
    for m in metrics:
        comp[f"{m} 변화"] = comp[f"{m} (5개)"] - comp[f"{m} (4개)"]
    comp.to_csv(HERE / "comparison_4_vs_5.csv", encoding="utf-8-sig")
    pd.set_option("display.width", 250)
    print(comp[[c for c in comp.columns if "변화" in c]].round(3).to_string())
    print()
    print(comp[["ROC-AUC (4개)", "ROC-AUC (5개)", "정규화 PR-AUC (4개)", "정규화 PR-AUC (5개)",
                "F1 (4개)", "F1 (5개)"]].round(3).to_string())


if __name__ == "__main__":
    main()
