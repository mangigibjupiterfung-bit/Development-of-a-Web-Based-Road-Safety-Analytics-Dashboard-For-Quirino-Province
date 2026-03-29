
import pandas as pd
import numpy as np


def preprocess_accidents_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cleans and prepares accident data for analytics.
    DOES NOT rename columns or IDs.
    """

    df = df.copy()

    # =====================================================
    # 1. DATE CLEANING & CONSISTENCY
    # =====================================================
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["date_parsed"] = df["date"]  # keep your existing usage

    # Drop rows with invalid dates (analytics-safe)
    df = df[df["date_parsed"].notna()]

    # =====================================================
    # 2. STRING NORMALIZATION (CATEGORICAL DATA)
    # =====================================================
    text_columns = [
        "barangay",
        "municipality",
        "day_night",
        "weather_conditions",
        "road_conditions",
        "light_conditions",
        "type_of_road",
        "type_of_accident",
        "driver_age_group",
    ]

    for col in text_columns:
        if col in df.columns:
            df[col] = (
                df[col]
                .astype(str)
                .str.strip()
                .str.lower()
                .replace({
                    "nan": "",
                    "none": "",
                    "n/a": "",
                })
            )

    # Standardize known values (NO renaming of columns)
    if "day_night" in df.columns:
        df["day_night"] = df["day_night"].replace({
            "daytime": "day",
            "nighttime": "night",
            "": "unknown"
        })

    # =====================================================
    # 3. NUMERIC SANITIZATION
    # =====================================================
    if "num_casualties" in df.columns:
        df["num_casualties"] = (
            pd.to_numeric(df["num_casualties"], errors="coerce")
            .fillna(0)
            .clip(lower=0)
            .astype(int)
        )

    if "time_of_day_hour" in df.columns:
        df["time_of_day_hour"] = (
            pd.to_numeric(df["time_of_day_hour"], errors="coerce")
            .where(lambda x: (x >= 0) & (x <= 23))
        )

    # =====================================================
    # 4. MISSING VALUE STRATEGY (ANALYTICS-SAFE)
    # =====================================================
    fill_defaults = {
        "weather_conditions": "No Records",
        "road_conditions": "No Records",
        "light_conditions": "No Records",
        "driver_age_group": "No Records",
        "type_of_road": "No Records",
        "type_of_accident": "No Records",
        "day_night": "No Records",
    }

    for col, default in fill_defaults.items():
        if col in df.columns:
            df[col] = df[col].replace("", default)

    # =====================================================
    # 5. OUTLIER CONTROL (NON-DESTRUCTIVE)
    # =====================================================
    if "num_casualties" in df.columns:
        q99 = df["num_casualties"].quantile(0.99)
        df["num_casualties"] = df["num_casualties"].clip(upper=q99)

    # =====================================================
    # 6. FEATURE ENRICHMENT (NO BREAKING CHANGES)
    # =====================================================
    if "date_parsed" in df.columns:
        df["year"] = df["date_parsed"].dt.year
        df["month"] = df["date_parsed"].dt.month
        df["day_of_week"] = df["date_parsed"].dt.day_name()

    # =====================================================
    # 7. FINAL SAFETY CHECK
    # =====================================================
    df.reset_index(drop=True, inplace=True)
    
        # =====================================================
    # 8. DUPLICATE HANDLING (SAFE FOR ANALYTICS)
    # =====================================================
    duplicate_keys = [
        "date_parsed",
        "time_of_day_hour",
        "barangay",
        "municipality",
        "type_of_accident",
        "vehicle_type",
    ]

    existing_keys = [col for col in duplicate_keys if col in df.columns]

    if existing_keys:
        before = len(df)

        df = (
            df
            .sort_values(by=existing_keys)
            .drop_duplicates(subset=existing_keys, keep="first")
        )

        after = len(df)
        df.attrs["duplicates_removed"] = before - after


    return df

