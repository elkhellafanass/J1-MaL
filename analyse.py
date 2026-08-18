import csv
import os
import sys
import urllib.request

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

DATA_URL = (
    "https://raw.githubusercontent.com/planetsig/ufo-reports/master/"
    "csv-data/ufo-complete-geocoded-time-standardized.csv"
)
DATA_PATH = "releves_klaxo3.csv"
RANDOM_STATE = 42

COLS = ["datetime", "city", "state", "country", "shape", "duration_seconds",
        "duration_hours_min", "comments", "date_posted", "latitude", "longitude"]


def download_data():
    if not os.path.exists(DATA_PATH):
        urllib.request.urlretrieve(DATA_URL, DATA_PATH)


def phase1_load():
    print("\n--- phase 1 ---")
    total = 0
    clean_rows = []
    misaligned_rows = []
    with open(DATA_PATH, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.reader(f):
            total += 1
            if len(row) == 11:
                clean_rows.append(row)
            else:
                misaligned_rows.append(row)

    print("lignes fichier:", total)
    print("chargees:", len(clean_rows))
    print("mises a part:", len(misaligned_rows))

    # les lignes mises a part ont 12 champs (shape vide chez le temoin ->
    # tout est decale d'une case). exemple :
    print(misaligned_rows[0])

    return clean_rows, misaligned_rows


def phase2_types(clean_rows):
    print("\n--- phase 2 ---")
    df = pd.DataFrame(clean_rows, columns=COLS)

    df["duration_seconds_num"] = pd.to_numeric(df["duration_seconds"], errors="coerce")
    mask_dur_bad = df["duration_seconds_num"].isna() & (df["duration_seconds"] != "")
    print("duration_seconds resistent:", mask_dur_bad.sum(), df.loc[mask_dur_bad, "duration_seconds"].unique()[:10].tolist())

    df["latitude_num"] = pd.to_numeric(df["latitude"], errors="coerce")
    mask_lat_bad = df["latitude_num"].isna()
    print("latitude resistent:", mask_lat_bad.sum(), df.loc[mask_lat_bad, "latitude"].tolist())

    df["longitude_num"] = pd.to_numeric(df["longitude"], errors="coerce")
    print("longitude resistent:", df["longitude_num"].isna().sum())

    # 24:00 = convention pour minuit, on corrige plutot que de perdre la ligne
    is_midnight24 = df["datetime"].str.contains("24:00")
    dt_fixed = df["datetime"].str.replace(" 24:00", " 00:00", regex=False)
    df["datetime_dt"] = pd.to_datetime(dt_fixed, format="%m/%d/%Y %H:%M", errors="coerce")
    df.loc[is_midnight24, "datetime_dt"] += pd.Timedelta(days=1)
    print("datetime 24:00:", is_midnight24.sum())

    df["date_posted_dt"] = pd.to_datetime(df["date_posted"], format="%m/%d/%Y", errors="coerce")
    print("date_posted resistent:", df["date_posted_dt"].isna().sum())

    return df


def phase3_hoax_rule(df):
    print("\n--- phase 3 ---")
    comments_lower = df["comments"].str.lower().fillna("")
    df["is_hoax"] = comments_lower.str.contains("hoax", na=False).astype(int)
    print("canulars:", df["is_hoax"].sum(), "proportion:", df["is_hoax"].mean())

    neg_mask = comments_lower.str.contains(
        r"not a hoax|not hoax|isn.t a hoax|wasn.t a hoax|no hoax", regex=True
    )
    print("faux positifs connus (dit 'not a hoax'):", neg_mask.sum())
    print(df.loc[neg_mask, "comments"].iloc[0])

    return df


def prepare_features(df):
    df = df.copy()
    df["month"] = df["datetime_dt"].dt.month
    df["hour"] = df["datetime_dt"].dt.hour
    df["weekday"] = df["datetime_dt"].dt.dayofweek
    for c in ["month", "hour", "weekday", "duration_seconds_num", "latitude_num", "longitude_num"]:
        df[c] = df[c].fillna(df[c].median())
    df["comments_filled"] = df["comments"].fillna("")
    return df


CAT_COLS = ["state", "country", "shape"]
NUM_COLS = ["duration_seconds_num", "latitude_num", "longitude_num", "month", "hour", "weekday"]
TEXT_COL = "comments_filled"


def make_pipeline(use_comments):
    transformers = [
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=20), CAT_COLS),
        ("num", StandardScaler(), NUM_COLS),
    ]
    if use_comments:
        transformers.append(("text", TfidfVectorizer(max_features=3000), TEXT_COL))
    pre = ColumnTransformer(transformers)
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=RANDOM_STATE)
    return Pipeline([("pre", pre), ("clf", clf)])


def train_eval(df, use_comments):
    feat_cols = CAT_COLS + NUM_COLS + ([TEXT_COL] if use_comments else [])
    X = df[feat_cols]
    y = df["is_hoax"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=y
    )
    pipe = make_pipeline(use_comments)
    pipe.fit(X_train, y_train)
    pred = pipe.predict(X_test)
    precision = precision_score(y_test, pred, zero_division=0)
    recall = recall_score(y_test, pred, zero_division=0)
    accuracy = accuracy_score(y_test, pred)
    return precision, recall, accuracy


def phase4_first_model(df):
    print("\n--- phase 4 ---")
    df = prepare_features(df)
    precision, recall, accuracy = train_eval(df, use_comments=True)
    print("rappel:", round(recall * 100, 1), "precision:", round(precision * 100, 1))
    return df, precision, recall, accuracy


LEAKAGE_TABLE = [
    ("datetime", "temoin", "au moment de l'observation", "non"),
    ("city", "temoin", "au moment de l'observation", "non"),
    ("state", "temoin", "au moment de l'observation", "non"),
    ("country", "temoin", "au moment de l'observation", "non"),
    ("shape", "temoin", "au moment de l'observation", "non"),
    ("duration_seconds", "temoin", "au moment de l'observation", "non"),
    ("duration_hours_min", "temoin", "au moment de l'observation", "non"),
    ("comments", "temoin puis employe NUFORC", "le soir meme puis des semaines apres", "OUI"),
    ("date_posted", "employe / systeme", "des semaines apres", "non"),
    ("latitude", "geocodage", "apres coup", "non"),
    ("longitude", "geocodage", "apres coup", "non"),
]


def phase5_leakage(df, precision_before, recall_before):
    print("\n--- phase 5 ---")
    for row in LEAKAGE_TABLE:
        print(row)

    # comments contient la note de l'employe ("hoax") dont on a tire
    # l'etiquette en phase 3 -> fuite, on la retire du modele
    precision_after, recall_after, accuracy_after = train_eval(df, use_comments=False)

    print("rappel avant/apres:", round(recall_before * 100, 1), round(recall_after * 100, 1))
    print("precision avant/apres:", round(precision_before * 100, 1), round(precision_after * 100, 1))

    return precision_after, recall_after, accuracy_after


def phase6_baseline(df, accuracy_real, recall_real):
    print("\n--- phase 6 ---")
    y = df["is_hoax"]
    _, y_test = train_test_split(y, test_size=0.2, random_state=RANDOM_STATE, stratify=y)
    baseline_pred = np.zeros(len(y_test), dtype=int)
    baseline_acc = accuracy_score(y_test, baseline_pred)
    baseline_recall = recall_score(y_test, baseline_pred, zero_division=0)

    print("stagiaire exactitude/rappel:", round(baseline_acc * 100, 2), round(baseline_recall * 100, 1))
    print("mon modele exactitude/rappel:", round(accuracy_real * 100, 2), round(recall_real * 100, 1))


def main():
    download_data()
    clean_rows, misaligned_rows = phase1_load()
    df = phase2_types(clean_rows)
    df = phase3_hoax_rule(df)
    df, precision_before, recall_before, _ = phase4_first_model(df)
    precision_after, recall_after, accuracy_after = phase5_leakage(df, precision_before, recall_before)
    phase6_baseline(df, accuracy_after, recall_after)


if __name__ == "__main__":
    main()
