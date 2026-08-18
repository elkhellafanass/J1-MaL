import csv
import os
import re
import sys
import urllib.request

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_score, recall_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split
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


# ---------------------------------------------------------------------------
# phase 7 : plusieurs temoins, un seul evenement
# ---------------------------------------------------------------------------

def phase7_events(df, precision_before, recall_before):
    print("\n--- phase 7 ---")
    df = df.copy()
    df["obs_date"] = df["datetime_dt"].dt.date
    df["event_id"] = (df["city"].astype(str) + "|" + df["state"].astype(str) + "|"
                       + df["country"].astype(str) + "|" + df["obs_date"].astype(str))

    sizes = df.groupby("event_id").size()
    print("evenements avec plus d'un temoin:", (sizes > 1).sum())
    print("temoins du plus gros evenement:", sizes.max())

    c = df["comments"].fillna("")
    dup_mask = c.duplicated(keep=False) & (c.str.strip() != "")
    print("relevés dont le temoignage est recopie mot pour mot ailleurs:", dup_mask.sum())
    # ce sont surtout de courtes phrases generiques ("Fireball", "UFO") reutilisees
    # sur des evenements sans rapport entre eux, pas des lignes dupliquees par erreur
    # (aucune ligne n'est identique sur les 11 colonnes) -> on les garde toutes.

    df = prepare_features(df)
    X = df[CAT_COLS + NUM_COLS]
    y = df["is_hoax"]

    # la decoupe d'hier (aleatoire, sans notion d'evenement)
    X_train, X_test = train_test_split(X, test_size=0.2, random_state=RANDOM_STATE, stratify=y)[:2]
    train_events = set(df.loc[X_train.index, "event_id"])
    test_events = set(df.loc[X_test.index, "event_id"])
    straddling = train_events & test_events
    print("relevés a cheval sur les deux cotes hier:", df["event_id"].isin(straddling).sum())

    # nouvelle decoupe : un evenement entier d'un seul cote
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE)
    train_idx, test_idx = next(gss.split(X, y, groups=df["event_id"]))
    pipe = make_pipeline(use_comments=False)
    pipe.fit(X.iloc[train_idx], y.iloc[train_idx])
    pred = pipe.predict(X.iloc[test_idx])
    recall_after = recall_score(y.iloc[test_idx], pred, zero_division=0)
    precision_after = precision_score(y.iloc[test_idx], pred, zero_division=0)
    print("rappel avant/apres:", round(recall_before * 100, 1), round(recall_after * 100, 1))
    print("precision avant/apres:", round(precision_before * 100, 1), round(precision_after * 100, 1))

    biggest = sizes.idxmax()
    print("exemple d'evenement entier (tous les temoins, meme cote garanti):")
    print(df.loc[df["event_id"] == biggest, ["datetime", "city", "state", "shape"]].to_string())

    return precision_after, recall_after


# ---------------------------------------------------------------------------
# phase 8 : l'ordre des choses
# ---------------------------------------------------------------------------

def temporal_split(df, frac=0.8):
    df_sorted = df.sort_values("date_posted_dt").reset_index(drop=True)
    cut = int(len(df_sorted) * frac)
    return df_sorted.iloc[:cut].copy(), df_sorted.iloc[cut:].copy(), df_sorted.loc[cut, "date_posted_dt"]


def phase8_temporal_split(df, precision_before, recall_before):
    print("\n--- phase 8 ---")
    # on coupe sur date_posted (date de reception au Bureau), pas sur la date
    # d'observation : le systeme en production ne connait que ce qui a deja
    # ete recu, jamais l'observation elle-meme avant qu'elle n'arrive
    train_df, test_df, cutoff = temporal_split(df)
    print("date de coupure:", cutoff.date())
    print("relevés de chaque cote:", len(train_df), len(test_df))
    print("proportion de canulars de chaque cote:", round(train_df["is_hoax"].mean() * 100, 2), round(test_df["is_hoax"].mean() * 100, 2))

    pipe = make_pipeline(use_comments=False)
    pipe.fit(train_df[CAT_COLS + NUM_COLS], train_df["is_hoax"])
    pred = pipe.predict(test_df[CAT_COLS + NUM_COLS])
    recall_after = recall_score(test_df["is_hoax"], pred, zero_division=0)
    precision_after = precision_score(test_df["is_hoax"], pred, zero_division=0)
    print("rappel avant/apres:", round(recall_before * 100, 1), round(recall_after * 100, 1))
    print("precision avant/apres:", round(precision_before * 100, 1), round(precision_after * 100, 1))

    return precision_after, recall_after


# ---------------------------------------------------------------------------
# phase 9 : les cases vides
# ---------------------------------------------------------------------------

def phase9_missingness(df):
    print("\n--- phase 9 ---")
    empty_counts = {c: (df[c].fillna("").str.strip() == "").sum()
                     for c in ["city", "state", "country", "shape", "duration_hours_min"]}
    top3 = sorted(empty_counts.items(), key=lambda kv: -kv[1])[:3]
    print("colonnes les plus trouees:", top3)

    for col, _ in top3:
        empty = df[col].fillna("").str.strip() == ""
        print(col, "canular avec trou:", round(df.loc[empty, "is_hoax"].mean() * 100, 2),
              "canular sans trou:", round(df.loc[~empty, "is_hoax"].mean() * 100, 2))
    # le trou est plus souvent associe a un canular que la moyenne -> on ne le
    # bouche pas silencieusement. les colonnes categorielles gardent la chaine
    # vide comme categorie a part (deja le cas avec le one-hot encoder), et un
    # indicateur duration_missing est ajoute en phase 11 pour la duree.


# ---------------------------------------------------------------------------
# phase 10 : la chaine de traitement du Bureau
# ---------------------------------------------------------------------------

def make_pipeline_v2(cat_cols, num_cols):
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=20), cat_cols),
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), num_cols),
    ])
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=RANDOM_STATE)
    return Pipeline([("pre", pre), ("clf", clf)])


def phase10_pipeline(df, precision_before, recall_before):
    print("\n--- phase 10 ---")
    train_df, test_df, _ = temporal_split(df)
    print("proportion de canulars train/test:", round(train_df["is_hoax"].mean() * 100, 2), round(test_df["is_hoax"].mean() * 100, 2))

    # SimpleImputer est mis DANS le pipeline : sa mediane est apprise avec
    # pipe.fit(train), jamais sur le fichier entier
    pipe = make_pipeline_v2(CAT_COLS, NUM_COLS)
    pipe.fit(train_df[CAT_COLS + NUM_COLS], train_df["is_hoax"])
    pred = pipe.predict(test_df[CAT_COLS + NUM_COLS])
    recall_after = recall_score(test_df["is_hoax"], pred, zero_division=0)
    precision_after = precision_score(test_df["is_hoax"], pred, zero_division=0)
    print("rappel avant/apres:", round(recall_before * 100, 1), round(recall_after * 100, 1))
    print("precision avant/apres:", round(precision_before * 100, 1), round(precision_after * 100, 1))

    sample = pd.DataFrame([{
        "state": "ca", "country": "us", "shape": "light",
        "duration_seconds_num": 120, "latitude_num": 34.0, "longitude_num": -118.0,
        "month": 7, "hour": 22, "weekday": 5,
    }])
    print("ligne inventee -> prediction:", pipe.predict(sample)[0], "proba canular:", round(pipe.predict_proba(sample)[0][1], 4))

    return precision_after, recall_after


# ---------------------------------------------------------------------------
# phase 11 : combien de temps ca a dure
# ---------------------------------------------------------------------------

WORD_NUM = {"a": "1", "an": "1", "one": "1", "two": "2", "three": "3", "four": "4",
            "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
            "half": "1/2"}
UNIT_SECONDS = {"sec": 1, "secs": 1, "second": 1, "seconds": 1, "s": 1,
                "min": 60, "mins": 60, "minute": 60, "minutes": 60, "m": 60,
                "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "h": 3600,
                "day": 86400, "days": 86400}
_NUM_RE = r"\d+(?:\.\d+)?(?:\s+\d+/\d+)?|\d+/\d+"
_DURATION_PATTERN = re.compile(
    rf"({_NUM_RE})\s*(?:-\s*({_NUM_RE}))?\s*"
    r"(sec(?:ond)?s?|s\b|min(?:ute)?s?|m\b|h(?:ou)?rs?|hrs?|h\b|days?)",
    re.IGNORECASE
)


def _to_float(tok):
    tok = tok.strip()
    if " " in tok:
        whole, frac = tok.split(" ", 1)
        n, d = frac.split("/")
        return float(whole) + float(n) / float(d)
    if "/" in tok:
        n, d = tok.split("/")
        return float(n) / float(d)
    return float(tok)


def parse_duration_text(s):
    if not isinstance(s, str) or not s.strip():
        return None
    s = " ".join(WORD_NUM.get(t, t) for t in s.strip().lower().split())
    m = _DURATION_PATTERN.search(s)
    if not m:
        return None
    lo = _to_float(m.group(1))
    hi = _to_float(m.group(2)) if m.group(2) else lo
    unit = m.group(3).rstrip(".")
    mult = UNIT_SECONDS.get(unit)
    if mult is None:
        for key in UNIT_SECONDS:
            if unit.startswith(key):
                mult = UNIT_SECONDS[key]
                break
    if mult is None:
        return None
    return (lo + hi) / 2 * mult


def phase11_duration(df):
    print("\n--- phase 11 ---")
    df = df.copy()
    df["dur_text_sec"] = df["duration_hours_min"].apply(parse_duration_text)

    sec = df["duration_seconds_num"]
    txt = df["dur_text_sec"]
    # la colonne "propre" annonce parfois 0 alors que le texte du temoin est
    # lisible -> on recupere la duree depuis le texte dans ce cas precis
    use_text = (sec.isna() | (sec == 0)) & txt.notna()
    duration_clean = sec.where(~use_text, txt)
    duration_clean = duration_clean.where(duration_clean.notna() & (duration_clean > 0))

    both_valid = sec.notna() & (sec > 0) & txt.notna()
    contradiction = both_valid & (abs(sec - txt) > sec.clip(lower=1) * 0.5) & (abs(sec - txt) > 5)
    print("les deux colonnes se contredisent:", contradiction.sum())
    ex_idx = contradiction[contradiction].index[0]
    print("exemple:", df.loc[ex_idx, ["duration_seconds", "duration_hours_min"]].to_dict(), "-> texte =", round(txt.loc[ex_idx]), "s")

    more_than_day = duration_clean > 86400
    print("plus d'une journee annoncee:", more_than_day.sum())
    top3 = duration_clean.sort_values(ascending=False).head(3)
    print(df.loc[top3.index, ["city", "duration_seconds", "duration_hours_min"]].to_string())
    # une duree de plusieurs annees ne decrit pas une observation, mais une
    # habitude ou un phenomene recurrent -> on l'ecarte plutot que la garder
    duration_final = duration_clean.where(duration_clean <= 86400)

    print("duree mediane:", duration_final.median(), "secondes")
    print("inutilisable apres traitement:", duration_final.isna().sum())

    df["duration_final"] = duration_final
    df["duration_missing"] = duration_final.isna().astype(int)
    return df


# ---------------------------------------------------------------------------
# phase 12 : la ville et l'heure
# ---------------------------------------------------------------------------

def phase12_encoding(df, precision_before, recall_before):
    print("\n--- phase 12 ---")
    df = df.copy()
    df["month"] = df["datetime_dt"].dt.month
    df["weekday"] = df["datetime_dt"].dt.dayofweek
    hour = df["datetime_dt"].dt.hour
    df["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * hour / 24)

    def hour_dist(h1, h2):
        p1 = (np.sin(2 * np.pi * h1 / 24), np.cos(2 * np.pi * h1 / 24))
        p2 = (np.sin(2 * np.pi * h2 / 24), np.cos(2 * np.pi * h2 / 24))
        return round(float(np.hypot(p1[0] - p2[0], p1[1] - p2[1])), 3)

    print("distance 23h-0h:", hour_dist(23, 0), " distance 23h-20h:", hour_dist(23, 20))

    df["shape_clean"] = df["shape"].replace({"changed": "changing", "round": "circle"})
    print("formes distinctes apres fusion:", df.loc[df["shape_clean"] != "", "shape_clean"].nunique())

    n_villes = df["city"].nunique()
    n_villes_uniques = (df["city"].value_counts() == 1).sum()
    print("villes distinctes:", n_villes, " dont vues une seule fois:", n_villes_uniques)

    CAT2 = ["state", "country", "shape_clean", "city"]
    NUM2 = ["duration_final", "duration_missing", "latitude_num", "longitude_num", "month", "weekday", "hour_sin", "hour_cos"]

    print("largeur si la ville est encodee sans regroupement:", n_villes)

    train_df, test_df, _ = temporal_split(df)
    pipe = make_pipeline_v2(CAT2, NUM2)
    pipe.fit(train_df[CAT2 + NUM2], train_df["is_hoax"])
    width = pipe.named_steps["pre"].transform(train_df[CAT2 + NUM2]).shape[1]
    print("largeur reelle du tableau final:", width)

    pred = pipe.predict(test_df[CAT2 + NUM2])
    recall_after = recall_score(test_df["is_hoax"], pred, zero_division=0)
    precision_after = precision_score(test_df["is_hoax"], pred, zero_division=0)
    accuracy_after = accuracy_score(test_df["is_hoax"], pred)
    print("rappel avant/apres:", round(recall_before * 100, 1), round(recall_after * 100, 1))
    print("precision avant/apres:", round(precision_before * 100, 1), round(precision_after * 100, 1))

    sample = pd.DataFrame([{
        "state": "ca", "country": "us", "shape_clean": "light", "city": "inventville",
        "duration_final": 120, "duration_missing": 0, "latitude_num": 34.0, "longitude_num": -118.0,
        "month": 7, "weekday": 5, "hour_sin": np.sin(2 * np.pi * 22 / 24), "hour_cos": np.cos(2 * np.pi * 22 / 24),
    }])
    print("ligne inventee -> prediction:", pipe.predict(sample)[0], "proba canular:", round(pipe.predict_proba(sample)[0][1], 4))

    return precision_after, recall_after, accuracy_after, df, pipe, train_df, test_df, CAT2, NUM2


# ---------------------------------------------------------------------------
# phase 13 : la facture du Bureau
# ---------------------------------------------------------------------------

COST_FN = 30  # canular laisse passer
COST_FP = 2   # relevé honnête marque canular

def phase13_cost(pipe, test_df, CAT2, NUM2):
    print("\n--- phase 13 ---")
    proba = pipe.predict_proba(test_df[CAT2 + NUM2])[:, 1]
    y = test_df["is_hoax"].values

    seuils = np.arange(0.01, 1.0, 0.01)
    couts = []
    for seuil in seuils:
        pred = (proba >= seuil).astype(int)
        fn = ((y == 1) & (pred == 0)).sum()
        fp = ((y == 0) & (pred == 1)).sum()
        couts.append(fn * COST_FN + fp * COST_FP)
    couts = np.array(couts)
    best_i = couts.argmin()
    best_seuil, best_cost = seuils[best_i], couts[best_i]

    print("facture par tranche de seuil:")
    for s, c in zip(seuils[::10], couts[::10]):
        print("  ", round(s, 2), int(c))

    pred05 = (proba >= 0.5).astype(int)
    cost05 = (((y == 1) & (pred05 == 0)).sum() * COST_FN
              + ((y == 0) & (pred05 == 1)).sum() * COST_FP)

    print("seuil retenu:", round(best_seuil, 2))
    print("facture a 0.5:", cost05)
    print("facture au seuil retenu:", int(best_cost))
    print("ecart:", cost05 - int(best_cost))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.plot(seuils, couts)
        ax.axvline(best_seuil, color="green", linestyle="--", label=f"seuil retenu ({best_seuil:.2f})")
        ax.axvline(0.5, color="red", linestyle="--", label="seuil par defaut (0.5)")
        ax.set_xlabel("seuil")
        ax.set_ylabel("facture (credits)")
        ax.legend()
        fig.tight_layout()
        fig.savefig("facture_par_seuil.png", dpi=110)
        plt.close(fig)
        print("graphique sauvegarde: facture_par_seuil.png")
    except ImportError:
        pass

    return best_seuil, proba, y


# ---------------------------------------------------------------------------
# phase 14 : une promesse a 80%
# ---------------------------------------------------------------------------

def phase14_calibration(pipe, train_df, test_df, CAT2, NUM2, proba, y):
    print("\n--- phase 14 ---")
    bins = np.arange(0, 1.01, 0.1)
    cat = pd.cut(proba, bins, include_lowest=True)
    tab = pd.DataFrame({"proba": proba, "y": y, "bin": cat})
    g = tab.groupby("bin", observed=True).agg(n=("y", "size"), annonce=("proba", "mean"), reel=("y", "mean"))
    print(g)
    # le systeme annonce systematiquement plus haut que ce qui se produit
    # vraiment -> trop confiant, dans chaque tranche

    from sklearn.calibration import CalibratedClassifierCV
    cal = CalibratedClassifierCV(make_pipeline_v2(CAT2, NUM2), method="sigmoid", cv=5)
    cal.fit(train_df[CAT2 + NUM2], train_df["is_hoax"])
    proba_cal = cal.predict_proba(test_df[CAT2 + NUM2])[:, 1]

    tab2 = pd.DataFrame({"proba": proba_cal, "y": y})
    tab2["bin"] = pd.qcut(tab2["proba"], 8, duplicates="drop")
    g2 = tab2.groupby("bin", observed=True).agg(n=("y", "size"), annonce=("proba", "mean"), reel=("y", "mean"))
    print(g2)

    return cal


# ---------------------------------------------------------------------------
# phase 15 : deux analystes, deux chiffres
# ---------------------------------------------------------------------------

def phase15_intervalle(df, CAT2, NUM2, n_splits=20):
    print("\n--- phase 15 ---")
    X = df[CAT2 + NUM2]
    y = df["is_hoax"]
    groups = df["event_id"]

    recalls = []
    for seed in range(n_splits):
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
        train_idx, test_idx = next(gss.split(X, y, groups))
        pipe = make_pipeline_v2(CAT2, NUM2)
        pipe.fit(X.iloc[train_idx], y.iloc[train_idx])
        pred = pipe.predict(X.iloc[test_idx])
        recalls.append(recall_score(y.iloc[test_idx], pred, zero_division=0))

    print("decoupes utilisees:", n_splits)
    print("rappel min/moyen/max:", round(min(recalls) * 100, 1), round(np.mean(recalls) * 100, 1), round(max(recalls) * 100, 1))
    return recalls


# ---------------------------------------------------------------------------
# phase 16 : trois dossiers sur le bureau
# ---------------------------------------------------------------------------

def phase16_explications(pipe, test_df, CAT2, NUM2, proba, y, seuil):
    print("\n--- phase 16 ---")
    X_test = test_df[CAT2 + NUM2]
    pred = (proba >= seuil).astype(int)

    idx_confident = int(np.argsort(-proba)[0])
    above = np.where(proba >= seuil)[0]
    idx_borderline = int(above[np.argsort(proba[above])[0]])
    missed = np.where((y == 1) & (pred == 0))[0]
    idx_missed = int(missed[np.argsort(-proba[missed])[0]])

    pre = pipe.named_steps["pre"]
    clf = pipe.named_steps["clf"]
    feat_names = pre.get_feature_names_out()
    coefs = clf.coef_[0]
    Xt = pre.transform(X_test)
    if hasattr(Xt, "toarray"):
        Xt = Xt.toarray()

    dossiers = {"confiant": idx_confident, "limite": idx_borderline, "rate": idx_missed}
    for label, idx in dossiers.items():
        row = test_df.iloc[idx]
        print(label, "proba=", round(float(proba[idx]), 4), "y=", int(y[idx]),
              row[["datetime", "city", "state", "shape_clean"]].to_dict())
        contrib = coefs * Xt[idx]
        top = np.argsort(-np.abs(contrib))[:5]
        for j in top:
            print("   ", feat_names[j], round(float(contrib[j]), 3))

    from sklearn.metrics import average_precision_score
    baseline_ap = average_precision_score(y, proba)
    drops = []
    for c in CAT2 + NUM2:
        Xs = X_test.copy()
        Xs[c] = Xs[c].sample(frac=1, random_state=0).values
        p = pipe.predict_proba(Xs)[:, 1]
        drops.append((c, baseline_ap - average_precision_score(y, p)))
    drops.sort(key=lambda t: -t[1])
    print("classement des colonnes (baisse de l'AP quand on la melange):")
    for c, d in drops:
        print("  ", c, round(d, 5))

    return dossiers


# ---------------------------------------------------------------------------
# phase 17 : l'angle mort du Bureau
# ---------------------------------------------------------------------------

def zone_of(country):
    if country == "us":
        return "US"
    if country == "ca":
        return "Canada"
    if country == "gb":
        return "UK"
    return "Autres"


def phase17_zones(test_df, proba, y, seuil):
    print("\n--- phase 17 ---")
    pred = (proba >= seuil).astype(int)
    zones = test_df["country"].apply(zone_of).values

    print("GLOBAL", "n=", len(y), "canular%=", round(y.mean() * 100, 2),
          "rappel=", round(recall_score(y, pred, zero_division=0) * 100, 1),
          "precision=", round(precision_score(y, pred, zero_division=0) * 100, 2))
    for z in ["US", "Canada", "UK", "Autres"]:
        m = zones == z
        yt, pr = y[m], pred[m]
        print(z, "n=", int(m.sum()), "n_canular=", int(yt.sum()), "canular%=", round(yt.mean() * 100, 2),
              "rappel=", round(recall_score(yt, pr, zero_division=0) * 100, 1),
              "precision=", round(precision_score(yt, pr, zero_division=0) * 100, 2))


# ---------------------------------------------------------------------------
# phase 18 : la transmission d'archive
# ---------------------------------------------------------------------------

def phase18_derive(df, CAT2, NUM2, recall8, precision8):
    print("\n--- phase 18 ---")
    year = df["date_posted_dt"].dt.year
    g = df.groupby(year)["is_hoax"].agg(n="size", taux="mean")
    print(g)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(g.index, g["taux"] * 100, marker="o")
        ax.set_xlabel("annee de reception (date_posted)")
        ax.set_ylabel("% de canulars")
        ax.set_title("proportion de canulars par annee")
        fig.tight_layout()
        fig.savefig("canulars_par_annee.png", dpi=110)
        plt.close(fig)
        print("graphique sauvegarde: canulars_par_annee.png")
    except ImportError:
        print("matplotlib absent, graphique non genere")

    train_df2, test_df2, cutoff2 = temporal_split(df, frac=0.5)
    print("coupure 50/50:", cutoff2.date())
    print("canular train/test (50/50):", round(train_df2["is_hoax"].mean() * 100, 2), round(test_df2["is_hoax"].mean() * 100, 2))
    pipe2 = make_pipeline_v2(CAT2, NUM2)
    pipe2.fit(train_df2[CAT2 + NUM2], train_df2["is_hoax"])
    pred2 = pipe2.predict(test_df2[CAT2 + NUM2])
    recall2 = recall_score(test_df2["is_hoax"], pred2, zero_division=0)
    precision2 = precision_score(test_df2["is_hoax"], pred2, zero_division=0)
    print("rappel phase8 vs 50/50:", round(recall8 * 100, 1), round(recall2 * 100, 1))
    print("precision phase8 vs 50/50:", round(precision8 * 100, 1), round(precision2 * 100, 2))


def main():
    download_data()
    clean_rows, misaligned_rows = phase1_load()
    df = phase2_types(clean_rows)
    df = phase3_hoax_rule(df)
    df, precision4, recall4, _ = phase4_first_model(df)
    precision5, recall5, accuracy5 = phase5_leakage(df, precision4, recall4)
    phase6_baseline(df, accuracy5, recall5)

    precision7, recall7 = phase7_events(df, precision5, recall5)
    precision8, recall8 = phase8_temporal_split(df, precision7, recall7)
    phase9_missingness(df)
    precision10, recall10 = phase10_pipeline(df, precision8, recall8)
    df = phase11_duration(df)
    precision12, recall12, _, df, pipe, train_df, test_df, CAT2, NUM2 = phase12_encoding(df, precision10, recall10)

    seuil, proba, y = phase13_cost(pipe, test_df, CAT2, NUM2)
    phase14_calibration(pipe, train_df, test_df, CAT2, NUM2, proba, y)

    df["obs_date"] = df["datetime_dt"].dt.date
    df["event_id"] = (df["city"].astype(str) + "|" + df["state"].astype(str) + "|"
                       + df["country"].astype(str) + "|" + df["obs_date"].astype(str))
    phase15_intervalle(df, CAT2, NUM2)

    phase16_explications(pipe, test_df, CAT2, NUM2, proba, y, seuil)
    phase17_zones(test_df, proba, y, seuil)
    phase18_derive(df, CAT2, NUM2, recall8, precision8)


if __name__ == "__main__":
    main()
