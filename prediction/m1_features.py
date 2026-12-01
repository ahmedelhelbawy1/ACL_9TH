"""Milestone 1 feature engineering, moved out of M1.ipynb unchanged.

The cleaning and feature code below is a line-by-line copy of M1.ipynb cells 11–50
(sentinel replacement, results de-duplication rule, qualifying/grid features, driver
and team form with shift(1), leakage-safe standings). Keeping it identical means the
app builds exactly the features the saved model was trained on, with the same
leakage rules (only races strictly before the scored race).
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
import pandas as pd

SEED = 42
FIRST_YEAR = 2003
FEATURES = [
    "quali_position", "quali_gap_pct",                    # qualifying
    "grid_pos", "pit_lane_start", "grid_penalty",         # grid
    "driver_avg_finish_3", "driver_podium_rate_5",        # driver form
    "team_avg_finish_3", "team_podium_rate_5",            # team form
    "rank_before", "points_share_before",                 # standings
]
TARGET = "podium"


def data_path() -> str:
    path = os.environ.get("F1_DATA_PATH", "data/")
    return path if path.endswith(("/", "\\")) else path + "/"


@lru_cache(maxsize=1)
def load_tables(path: str | None = None) -> dict[str, pd.DataFrame]:
    path = path or data_path()
    names = ["races", "drivers", "constructors", "status", "driver_standings", "results",
             "circuits", "qualifying"]
    t = {n: pd.read_csv(path + n + ".csv") for n in names}
    # M1 cell 11: '\N' sentinels -> real missing values
    for df in t.values():
        df.replace("\\N", pd.NA, inplace=True)
    # M1 cell 13 / 14: semantic typing
    t["races"]["date"] = pd.to_datetime(t["races"]["date"], errors="coerce")
    for col in ["grid", "positionOrder", "points", "laps"]:
        t["results"][col] = pd.to_numeric(t["results"][col], errors="coerce")
    # M1 cell 19: one row per (raceId, driverId) — shared-drive rule
    t["results_clean"] = (
        t["results"].sort_values(["grid", "positionOrder"], ascending=[False, True])
                    .drop_duplicates(subset=["raceId", "driverId"])
                    .sort_index()
    )
    return t


def to_seconds(t):
    """'1:26.572' -> 86.572 | missing -> NaN | already a number -> unchanged"""
    if pd.isna(t):
        return np.nan
    if isinstance(t, (int, float)):
        return float(t)
    try:
        minutes, seconds = str(t).split(":")
        return int(minutes) * 60 + float(seconds)
    except ValueError:
        return np.nan


@lru_cache(maxsize=1)
def build_feature_table(path: str | None = None) -> pd.DataFrame:
    """All driver-race rows of every year with the 11 M1 features (M1 cells 42–48)."""
    t = load_tables(path)
    races, status, qualifying, driver_standings = t["races"], t["status"], t["qualifying"], t["driver_standings"]
    results_clean = t["results_clean"]

    # 3.1 Base table and target
    feat = results_clean[["raceId", "driverId", "constructorId", "grid", "positionOrder", "statusId"]].copy()
    feat = feat.merge(races[["raceId", "year", "round", "date"]], on="raceId", how="left")
    feat = feat.merge(status[["statusId", "status"]], on="statusId", how="left")
    did_not_qualify = feat["status"].str.contains("qualify|107", case=False, na=False)
    feat = feat[~did_not_qualify].copy()
    feat["podium"] = (feat["positionOrder"] <= 3).astype(int)
    feat = feat.sort_values(["date", "raceId"]).reset_index(drop=True)

    # 3.2 Qualifying and grid features
    quali = qualifying[["raceId", "driverId", "position", "q1"]].copy()
    quali["quali_position"] = pd.to_numeric(quali["position"], errors="coerce")
    quali["q1_sec"] = quali["q1"].apply(to_seconds)
    fastest_q1 = quali.groupby("raceId")["q1_sec"].transform("min")
    quali["quali_gap_pct"] = ((quali["q1_sec"] - fastest_q1) / fastest_q1 * 100).clip(upper=7)
    feat = feat.merge(quali[["raceId", "driverId", "quali_position", "quali_gap_pct"]],
                      on=["raceId", "driverId"], how="left")
    field_size = feat.groupby("raceId")["driverId"].transform("count")
    feat["pit_lane_start"] = (feat["grid"] == 0).astype(int)
    feat["grid_pos"] = np.where(feat["grid"] == 0, field_size, feat["grid"])
    feat["grid_penalty"] = feat["grid_pos"] - feat["quali_position"]

    # 3.3 Driver form and team form (past races only)
    by_driver = feat.groupby("driverId")
    feat["driver_avg_finish_3"] = by_driver["positionOrder"].transform(
        lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    feat["driver_podium_rate_5"] = by_driver["podium"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    team = (feat.groupby(["raceId", "constructorId", "date"], as_index=False)
                .agg(team_finish=("positionOrder", "mean"), team_podium=("podium", "mean"))
                .sort_values(["date", "raceId"]))
    by_team = team.groupby("constructorId")
    team["team_avg_finish_3"] = by_team["team_finish"].transform(
        lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    team["team_podium_rate_5"] = by_team["team_podium"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    feat = feat.merge(team[["raceId", "constructorId", "team_avg_finish_3", "team_podium_rate_5"]],
                      on=["raceId", "constructorId"], how="left")

    # 3.4 Leakage-safe standings
    stand = driver_standings[["raceId", "driverId", "points", "position"]].merge(
        races[["raceId", "year", "date"]], on="raceId", how="left")
    stand = stand.sort_values(["date", "raceId"])
    by_season = stand.groupby(["driverId", "year"])
    stand["points_before"] = by_season["points"].shift(1).fillna(0)
    stand["rank_before"] = by_season["position"].shift(1)
    leader_points = stand.groupby("raceId")["points_before"].transform("max")
    stand["points_share_before"] = np.where(leader_points > 0, stand["points_before"] / leader_points, 0)
    feat = feat.merge(stand[["raceId", "driverId", "rank_before", "points_share_before"]],
                      on=["raceId", "driverId"], how="left")
    # keep the team table for history-based feature building (not a model input)
    feat.attrs["team_table"] = team
    return feat


def splits(feat: pd.DataFrame):
    """M1 cell 50: 2003+ only; train 2003–2019, validation 2020–21, test 2022–24."""
    model_df = feat[feat["year"] >= FIRST_YEAR].copy()
    train = model_df[model_df["year"] <= 2019]
    val = model_df[model_df["year"].between(2020, 2021)]
    test = model_df[model_df["year"] >= 2022]
    return model_df, train, val, test
