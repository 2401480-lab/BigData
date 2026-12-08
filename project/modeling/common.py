"""모델링 노트북(01~04)이 함께 쓰는 코드.

세 모델이 같은 데이터, 같은 fold 분할, 같은 절차로 평가되도록 여기 한 곳에 둔다.

절차 (레이블마다 따로, Binary Relevance)
1. 바깥 5-fold (StratifiedGroupKFold): 성능 평가. 모든 사료가 한 번씩 평가 fold에 들어간다.
2. 안쪽 5-fold: 바깥 fold의 학습 데이터 안에서만
   - 하이퍼파라미터 후보마다 out-of-fold 확률을 구해 PR-AUC(평균 정밀도)가 가장 높은 조합을 고르고,
   - 그 조합의 out-of-fold 확률로 F1이 가장 높은 분류 기준값을 정한다.
3. 고른 조합으로 바깥 학습 데이터 전체를 다시 학습해 바깥 평가 fold를 예측하고, 기준값으로 0/1을 정한다.
4. 바깥 5개 fold의 예측을 모아 지표를 계산한다.

같은 배합(성분 4개 값이 같은 사료)은 바깥·안쪽 모두 항상 같은 fold에 넣는다.
"""
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold

PROJECT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT / "preprocessing/output/model_dataset.csv"  # Hadoop 전처리 결과 (1,546건)
RESULT_DIR = PROJECT / "result"

X_COLS = ["건물기준_조단백_pct", "건물기준_조지방_pct", "건물기준_조섬유_pct", "건물기준_조회분_pct"]
X_NAMES = ["조단백", "조지방", "조섬유", "조회분"]
LABELS = ["renal_urinary", "weight_management", "digestive"]
SEED = 42
N_OUTER = 5
N_INNER = 5


def load_data():
    """입력 데이터와 같은 배합 그룹 번호를 돌려준다. 사료형태가 빈칸인 5건은 빼고 1,541건을 쓴다."""
    df = pd.read_csv(DATA_PATH, encoding="utf-8-sig", dtype={"상품ID": str})
    df = df[df["사료형태"].notna()].astype({"사료형태": int}).reset_index(drop=True)
    assert df[X_COLS].notna().all().all(), "성분 결측이 남아 있다"
    profile = df[X_COLS].round(1).astype(str).agg("|".join, axis=1)
    groups = pd.factorize(profile)[0]
    return df, df[X_COLS].to_numpy(), groups


def folds(y, groups, n_splits, seed=SEED):
    return list(StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed).split(
        np.zeros(len(y)), y, groups))


def param_grid(grid):
    keys = list(grid)
    return [dict(zip(keys, values)) for values in product(*grid.values())]


def best_threshold(y, p):
    """F1이 가장 높은 기준값."""
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec[:-1] * rec[:-1] / np.clip(prec[:-1] + rec[:-1], 1e-12, None)
    return float(thr[np.nanargmax(f1)])


def normalized_ap(y, p):
    base = y.mean()
    return (average_precision_score(y, p) - base) / (1 - base)


def metrics(y, p, pred):
    return {"ROC-AUC": roc_auc_score(y, p), "PR-AUC": average_precision_score(y, p),
            "정규화 PR-AUC": normalized_ap(y, p), "정밀도": precision_score(y, pred, zero_division=0),
            "재현율": recall_score(y, pred), "F1": f1_score(y, pred), "양성 비율": y.mean()}


def nested_cv(make_model, grid, X, y, groups, fit_params=None):
    """중첩 교차검증 한 레이블분.

    make_model(params, y_train) -> 학습 전 모델 (y_train은 XGBoost의 scale_pos_weight 계산용)
    돌려주는 값: 바깥 out-of-fold 확률, 0/1 예측, fold별 기록(DataFrame), 각 fold의 학습된 모델과 평가 인덱스
    """
    candidates = param_grid(grid)
    p_out = np.zeros(len(y))
    pred_out = np.zeros(len(y), dtype=int)
    records, fitted = [], []
    for k, (tr, te) in enumerate(folds(y, groups, N_OUTER)):
        inner = folds(y[tr], groups[tr], N_INNER)
        best = None
        for params in candidates:
            p_in = np.zeros(len(tr))
            for itr, ite in inner:
                m = make_model(params, y[tr][itr]).fit(X[tr][itr], y[tr][itr])
                p_in[ite] = m.predict_proba(X[tr][ite])[:, 1]
            score = average_precision_score(y[tr], p_in)
            if best is None or score > best[0]:
                best = (score, params, p_in)
        score, params, p_in = best
        tau = best_threshold(y[tr], p_in)
        model = make_model(params, y[tr]).fit(X[tr], y[tr])
        p_out[te] = model.predict_proba(X[te])[:, 1]
        pred_out[te] = (p_out[te] >= tau).astype(int)
        records.append({"fold": k + 1, **{f"선택: {key}": v for key, v in params.items()},
                        "안쪽 PR-AUC": score, "기준값": tau, **metrics(y[te], p_out[te], pred_out[te])})
        fitted.append((model, te))
    return p_out, pred_out, pd.DataFrame(records), fitted


def summarize(label, y, p, pred, fold_df):
    """바깥 fold 예측을 모은 지표 + fold 간 표준편차."""
    row = {"라벨": label, "양성 수": int(y.sum()), **metrics(y, p, pred)}
    for col in ["ROC-AUC", "정규화 PR-AUC", "정밀도", "재현율", "F1"]:
        row[f"{col} 표준편차"] = fold_df[col].std()
    return row


def fold_permutation_importance(fitted, X, y, n_repeats=20):
    """바깥 평가 fold마다 순열 중요도(PR-AUC 감소량)를 구해 평균한다."""
    rows = []
    for model, te in fitted:
        r = permutation_importance(model, X[te], y[te], scoring="average_precision", n_repeats=n_repeats,
                                   random_state=SEED, n_jobs=1)
        rows.append(r.importances_mean)
    imp = np.array(rows)
    return pd.DataFrame({"성분": X_NAMES, "중요도 평균": imp.mean(axis=0), "중요도 표준편차": imp.std(axis=0)})


def save_predictions(df, model_name, results, out_dir):
    """비교 노트북이 쓸 out-of-fold 예측을 저장한다."""
    rows = []
    for label, (p, pred) in results.items():
        rows.append(pd.DataFrame({"출처": df["출처"], "상품ID": df["상품ID"], "모델": model_name, "라벨": label,
                                  "정답": df[f"is_{label}"].to_numpy(), "확률": p, "예측": pred}))
    pd.concat(rows).to_csv(out_dir / "oof_predictions.csv", index=False, encoding="utf-8-sig")


def setup_plot():
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False
    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    plt.rcParams.update({
        "figure.facecolor": surface, "axes.facecolor": surface,
        "axes.edgecolor": grid, "axes.labelcolor": ink2, "axes.titlecolor": ink,
        "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": grid, "grid.linewidth": 0.8,
        "xtick.color": ink2, "ytick.color": ink2, "figure.dpi": 110,
    })
    return plt


LABEL_COLOR = {"renal_urinary": "#2a78d6", "weight_management": "#eb6834", "digestive": "#1baf7a"}
MODEL_COLOR = {"로지스틱 회귀": "#2a78d6", "랜덤 포레스트": "#eb6834", "XGBoost": "#1baf7a"}
