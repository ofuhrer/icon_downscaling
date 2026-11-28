#!/usr/bin/env python3
"""Build the HICAR readiness report artifact from completed local results."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sqlite3
import statistics
from tempfile import NamedTemporaryFile


SEASONS = ("DJF", "MAM", "JJA", "SON")
METRICS = {
    "temperature_2m_height_adjusted_k": ("2 m temperature", "K"),
    "relative_humidity_2m_percent": ("2 m relative humidity", "%"),
    "surface_pressure_height_adjusted_pa": ("Surface pressure, elevation adjusted", "Pa"),
    "precipitation_interval_kg_m2": ("Interval precipitation", "kg m^-2"),
    "global_shortwave_radiation_w_m2": ("Global shortwave radiation", "W m^-2"),
    "wind_speed_10m_m_s": ("10 m wind speed", "m s^-1"),
    "wind_vector": ("10 m wind vector", "m s^-1"),
}
EXTENDED_METRICS = {
    "snow_height_m": ("Snow height", "m"),
    "wind_direction": ("10 m wind direction", "degrees"),
}
REPORT_METRICS = {**METRICS, **EXTENDED_METRICS}
SEASON_LABELS = {
    "DJF": "Winter",
    "MAM": "Spring",
    "JJA": "Summer",
    "SON": "Fall",
}
SCALAR_STATS = {
    "temperature_2m_height_adjusted_k",
    "relative_humidity_2m_percent",
    "surface_pressure_height_adjusted_pa",
    "precipitation_interval_kg_m2",
    "global_shortwave_radiation_w_m2",
}
ERROR_ANATOMY_METRICS = SCALAR_STATS | {"wind_speed_10m_m_s"}
ERROR_ANATOMY_PANELS = (
    ("temperature", "temperature_2m_height_adjusted_k", "2 m temperature"),
    ("humidity", "relative_humidity_2m_percent", "2 m relative humidity"),
    ("pressure", "surface_pressure_height_adjusted_pa", "Surface pressure"),
    ("precipitation", "precipitation_interval_kg_m2", "Hourly precipitation"),
    ("shortwave", "global_shortwave_radiation_w_m2", "Global shortwave radiation"),
    ("snow", "snow_height_m", "Snow height"),
    ("wind_speed", "wind_speed_10m_m_s", "10 m wind speed"),
)
WIND_METRICS = {"wind_speed_10m_m_s", "wind_vector"}
TERRAIN_CLASS_LABELS = {
    "valley": "Valley (<−150 m)",
    "neutral": "Neutral (±150 m)",
    "ridge": "Ridge (>+150 m)",
    "terrain_valley_relative_lt_minus_150m": "Valley (<−150 m)",
    "terrain_neutral_relative_pm_150m": "Neutral (±150 m)",
    "terrain_ridge_relative_gt_150m": "Ridge (>+150 m)",
}
RIDGE_LEAD_STRATA = {
    "terrain_ridge_relative_gt_150m": "Terrain ridge (>150 m relative)",
    "station_elevation_ge_2000m": "Station elevation >=2000 m",
}
FINDINGS = ("seasonal_skill", "shortwave", "lead_time", "elevation_wind",
            "footprint_sensitivity", "inputs_and_grid", "restart")
TITLE = "Meteorological quality assessment of 200 m HICAR downscaling"
SEASON_ORDER = "CASE season WHEN 'DJF' THEN 1 WHEN 'MAM' THEN 2 WHEN 'JJA' THEN 3 ELSE 4 END"
QUERIES = {
    "seasonal_metrics": f"SELECT * FROM seasonal ORDER BY {SEASON_ORDER}, metric_order",
    "seasonal_population_sensitivity": f"SELECT * FROM seasonal_sensitivity ORDER BY {SEASON_ORDER}, metric_order, population_order",
    "lead_metrics": f"SELECT * FROM lead ORDER BY {SEASON_ORDER}, metric_order, lead_hour",
    "ridge_lead_metrics": f"SELECT * FROM ridge_lead ORDER BY {SEASON_ORDER}, stratum, lead_hour",
    "station_wind": f"SELECT * FROM station ORDER BY {SEASON_ORDER}, metric_order, station_elevation_m, station_key",
    "elevation_counts": f"SELECT * FROM elevation ORDER BY {SEASON_ORDER}, metric_order, stratification, stratum",
    "footprint_wind": f"SELECT * FROM footprint ORDER BY {SEASON_ORDER}, site_key, radius_km",
    "shortwave_summary": f"SELECT * FROM shortwave_summary ORDER BY {SEASON_ORDER}",
    "shortwave_scores": f"SELECT * FROM shortwave_scores ORDER BY {SEASON_ORDER}, score_order",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    value = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def load_evidence(inputs_path):
    """Load known report inputs and reject only missing/ambiguous evidence."""
    inputs_path = Path(inputs_path).resolve()
    if not inputs_path.is_file():
        raise ValueError(f"input manifest does not exist: {inputs_path}")
    spec = read_json(inputs_path)
    root, files = inputs_path.parent, spec["files"]

    def resolve(raw):
        relative = Path(raw)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"report input paths must be relative to {root}: {raw}")
        return relative.as_posix(), (root / relative).resolve()

    relative, paths = {}, {}
    for name in (
        "campaign_evidence", "geometry_validation", "restart_transition_audit",
        "national_summary", "station_season_csv", "reviewed_assessment",
    ):
        relative[name], paths[name] = resolve(files[name])
    if set(files["footprint_reports"]) != set(SEASONS):
        raise ValueError("footprint reports must cover DJF, MAM, JJA, and SON")
    relative["footprint_reports"], paths["footprint_reports"] = {}, {}
    for season in SEASONS:
        relative["footprint_reports"][season], paths["footprint_reports"][season] = resolve(
            files["footprint_reports"][season]
        )
    if set(files["evaluator_reports"]) != set(SEASONS):
        raise ValueError("evaluator reports must cover DJF, MAM, JJA, and SON")
    relative["evaluator_reports"], paths["evaluator_reports"] = {}, {}
    for season in SEASONS:
        relative["evaluator_reports"][season], paths["evaluator_reports"][season] = resolve(
            files["evaluator_reports"][season]
        )
    required = [path for name, path in paths.items()
                if name not in {"footprint_reports", "evaluator_reports"}]
    required += list(paths["footprint_reports"].values())
    required += list(paths["evaluator_reports"].values())
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise ValueError("required real result files are absent:\n- " + "\n- ".join(missing))

    evidence = {
        name: read_json(path) for name, path in paths.items()
        if name not in {"station_season_csv", "footprint_reports", "evaluator_reports"}
    }
    evidence["footprint_reports"] = {
        season: read_json(paths["footprint_reports"][season]) for season in SEASONS
    }
    evidence["evaluator_reports"] = {
        season: read_json(paths["evaluator_reports"][season]) for season in SEASONS
    }
    with paths["station_season_csv"].open(encoding="utf-8", newline="") as stream:
        evidence["station_rows"] = list(csv.DictReader(stream))
    national, campaign = evidence["national_summary"], evidence["campaign_evidence"]
    if set(national["coverage"]["events"]) != set(SEASONS) or set(national["lead_hour_tables"]) != set(SEASONS):
        raise ValueError("national station evidence must cover all four seasons")
    if len(evidence["station_rows"]) != int(national["station_season_row_count"]):
        raise ValueError("station CSV row count differs from the national summary")
    if set(event["season"] for event in campaign["seasonal_campaign"]["events"]) != set(SEASONS):
        raise ValueError("campaign evidence must cover all four seasons")
    events = campaign["seasonal_campaign"]["events"]
    expected_segments = sum(int(event["segment_count"]) for event in events)
    expected_transitions = sum(int(event["segment_count"]) - 1 for event in events)
    restart_audit = evidence["restart_transition_audit"]
    expected_restart_audit = {
        "schema": "hicar-restart-transition-audit/v1",
        "status": "PASS",
        "season_count": len(SEASONS),
        "completed_segment_count": expected_segments,
        "validated_transition_count": expected_transitions,
        "retained_final_restart_count": len(SEASONS),
        "all_transitions_validated": True,
        "all_final_restarts_present": True,
    }
    mismatches = {
        name: (restart_audit.get(name), expected)
        for name, expected in expected_restart_audit.items()
        if restart_audit.get(name) != expected
    }
    if mismatches:
        raise ValueError(f"restart transition audit is incomplete or mismatched: {mismatches}")
    for season, report in evidence["footprint_reports"].items():
        if (
            not report["data_quality"].get("required_ten_minute_samples_complete")
            or not report["sites"]
        ):
            raise ValueError(f"{season} footprint evidence is incomplete or time-mismatched")
    for season, report in evidence["evaluator_reports"].items():
        if report.get("event_name") is None or not report.get("site_metrics"):
            raise ValueError(f"{season} evaluator evidence is incomplete")
    assessment = evidence["reviewed_assessment"]
    if set(assessment["findings"]) != set(FINDINGS):
        raise ValueError("reviewed assessment must contain all report findings")
    if any(not assessment.get(name) for name in ("technical_summary", "limitations", "recommended_next_steps", "further_questions")):
        raise ValueError("reviewed assessment is missing summary, limitations, next steps, or questions")
    return {"generated_at": spec["snapshot_generated_at"], "relative": relative,
            "paths": paths, **evidence}


def query_rows(table, rows, query):
    """Run the exact SQLite selection recorded in artifact provenance."""
    columns = list(rows[0])
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(f"CREATE TABLE {table} ({', '.join(f'[{name}]' for name in columns)})")
        connection.executemany(
            f"INSERT INTO {table} VALUES ({','.join('?' for _ in columns)})",
            [[row.get(name) for name in columns] for row in rows],
        )
        cursor = connection.execute(query)
        fields = [item[0] for item in cursor.description]
        return [dict(zip(fields, values, strict=True)) for values in cursor.fetchall()]
    finally:
        connection.close()


def number(row, label, *names):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return float(value)
    raise ValueError(f"{label} is missing required postprocessor field: {' or '.join(names)}")


def normalized_difference(hicar, rea_l):
    scale = hicar + rea_l
    return (hicar - rea_l) / scale if scale else 0.0


def evaluation_pair_count(national):
    """Return the common positive whole-hour evaluation span for all events."""
    try:
        endpoint_counts = {
            int(event["matched_model_time_count"])
            for event in national["coverage"]["events"].values()
        }
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(
            "national coverage must report matched_model_time_count for every season"
        ) from error
    if len(endpoint_counts) != 1:
        raise ValueError("all seasons must have the same matched endpoint count")
    endpoint_count = next(iter(endpoint_counts))
    if endpoint_count < 2:
        raise ValueError("each season needs at least two matched hourly endpoints")
    return endpoint_count - 1


def scalar_stats(row, label, prefix):
    """Read bias/model/observation means from enhanced postprocessor rows."""
    if prefix == "equal_station_mean_":
        return {
            "hicar_bias": number(row, label, prefix + "hicar_bias"),
            "rea_l_bias": number(row, label, prefix + "rea_l_bias"),
            "hicar_model_mean": number(row, label, prefix + "hicar_model_mean"),
            "rea_l_model_mean": number(row, label, prefix + "rea_l_model_mean"),
            "hicar_observation_mean": number(row, label, prefix + "hicar_observation_mean", prefix + "observation_mean", prefix + "observation"),
            "rea_l_observation_mean": number(row, label, prefix + "rea_l_observation_mean", prefix + "observation_mean", prefix + "observation"),
            "hicar_mae": number(row, label, prefix + "hicar_mae"),
            "rea_l_mae": number(row, label, prefix + "rea_l_mae"),
            "hicar_centered_rmse": number(row, label, "equal_station_network_hicar_centered_rmse"),
            "rea_l_centered_rmse": number(row, label, "equal_station_network_rea_l_centered_rmse"),
            "hicar_rms_station_bias": number(
                row, label, "equal_station_rms_hicar_station_bias"
            ),
            "rea_l_rms_station_bias": number(
                row, label, "equal_station_rms_rea_l_station_bias"
            ),
        }
    return {
        "hicar_bias": number(row, label, "hicar_bias"),
        "rea_l_bias": number(row, label, "rea_l_bias"),
        "hicar_model_mean": number(row, label, "hicar_model_mean"),
        "rea_l_model_mean": number(row, label, "rea_l_model_mean"),
        "hicar_observation_mean": number(row, label, "hicar_observation_mean", "observation_mean"),
        "rea_l_observation_mean": number(row, label, "rea_l_observation_mean", "observation_mean"),
        "hicar_mae": number(row, label, "hicar_mae"),
        "rea_l_mae": number(row, label, "rea_l_mae"),
        "hicar_centered_rmse": number(row, label, "hicar_centered_rmse"),
        "rea_l_centered_rmse": number(row, label, "rea_l_centered_rmse"),
    }


def finite_values(rows, model, field):
    values = [row[model].get(field) for row in rows]
    return [float(value) for value in values
            if isinstance(value, (int, float)) and math.isfinite(value)]


def rms(values):
    return math.sqrt(sum(value * value for value in values) / len(values))


def aggregate_evaluator_metric(report, metric):
    """Create an equal-station seasonal aggregate from evaluator site metrics."""
    rows = []
    for site in report["site_metrics"].values():
        hicar = site.get("hicar", {}).get(metric, {})
        rea_l = site.get("rea_l", {}).get(metric, {})
        count = hicar.get("count")
        if count == rea_l.get("count") and isinstance(count, int) and count >= 20:
            rows.append({"hicar": hicar, "rea_l": rea_l})
    if not rows:
        raise ValueError(f"evaluator metric {metric} has no eligible equal-count stations")

    if metric == "wind_direction":
        rmse_field = "root_mean_squared_circular_error_degrees"
        mae_field = "mean_absolute_circular_error_degrees"
        bias_field = "circular_bias_degrees"
        centered_field = None
    else:
        rmse_field = "root_mean_squared_error"
        mae_field = "mean_absolute_error"
        bias_field = "bias"
        centered_field = "centered_root_mean_squared_error"

    result = {
        "paired_station_count": len(rows),
        "pair_count_total": sum(int(row["hicar"]["count"]) for row in rows),
        "unit": EXTENDED_METRICS[metric][1],
    }
    for model in ("hicar", "rea_l"):
        rmse_values = finite_values(rows, model, rmse_field)
        mae_values = finite_values(rows, model, mae_field)
        bias_values = finite_values(rows, model, bias_field)
        if len(rmse_values) != len(rows) or len(mae_values) != len(rows):
            raise ValueError(f"{metric}/{model} lacks complete RMSE or MAE evidence")
        result[f"{model}_rmse"] = rms(rmse_values)
        result[f"{model}_mae"] = sum(mae_values) / len(mae_values)
        result[f"{model}_bias"] = sum(bias_values) / len(bias_values)
        result[f"{model}_rms_station_bias"] = rms(bias_values)
        if centered_field:
            centered_values = finite_values(rows, model, centered_field)
            result[f"{model}_centered_rmse"] = rms(centered_values)
            correlations = finite_values(rows, model, "correlation")
            result[f"{model}_correlation"] = (
                statistics.median(correlations) if correlations else None
            )
            ratios = []
            for row in rows:
                item = row[model]
                observation_sd = item.get("observation_standard_deviation")
                model_sd = item.get("model_standard_deviation")
                if (
                    isinstance(observation_sd, (int, float))
                    and observation_sd > 0.0
                    and isinstance(model_sd, (int, float))
                    and math.isfinite(model_sd)
                ):
                    ratios.append(float(model_sd) / float(observation_sd))
            result[f"{model}_standard_deviation_ratio"] = (
                statistics.median(ratios) if ratios else None
            )
        else:
            result[f"{model}_centered_rmse"] = None
            result[f"{model}_correlation"] = None
            result[f"{model}_standard_deviation_ratio"] = None
    return result


def derive_datasets(evidence):
    national = evidence["national_summary"]
    event_pair_count = evaluation_pair_count(national)
    expected_lead_hours = set(range(1, event_pair_count + 1))
    seasonal = []
    seasonal_sensitivity = []
    for row in national["equal_station_summaries"]:
        metric = row["metric"]
        if row["subset"] not in {"national", "national_four_season_intersection"} or row["stratum"] != "all_sites" or metric not in METRICS:
            continue
        mean_station_hicar = number(
            row,
            f"seasonal {row['season']}/{metric}",
            "mean_station_hicar_rmse",
            "equal_station_mean_hicar_rmse",
        )
        mean_station_rea_l = number(
            row,
            f"seasonal {row['season']}/{metric}",
            "mean_station_rea_l_rmse",
            "equal_station_mean_rea_l_rmse",
        )
        hicar = number(
            row,
            f"seasonal {row['season']}/{metric}",
            "equal_station_network_hicar_rmse",
        )
        rea_l = number(
            row,
            f"seasonal {row['season']}/{metric}",
            "equal_station_network_rea_l_rmse",
        )
        pooled_hicar = float(row["network_pooled_hicar_rmse"])
        pooled_rea_l = float(row["network_pooled_rea_l_rmse"])
        population = ("All season-available stations" if row["subset"] == "national"
                      else "Four-season metric-eligible station intersection")
        item = {"season": row["season"], "metric": metric, "metric_label": METRICS[metric][0],
                "unit": METRICS[metric][1], "metric_order": list(METRICS).index(metric),
                "population": population, "population_order": 0 if row["subset"] == "national" else 1,
                "paired_station_count": int(row["paired_station_count"]),
                "primary_rmse_estimand": "equal_station_network_rmse",
                "hicar_rmse": hicar, "rea_l_rmse": rea_l,
                "rmse_delta": hicar - rea_l,
                "normalized_rmse_difference": normalized_difference(hicar, rea_l),
                "mean_station_hicar_rmse": mean_station_hicar,
                "mean_station_rea_l_rmse": mean_station_rea_l,
                "mean_station_rmse_delta": mean_station_hicar - mean_station_rea_l,
                "equal_station_network_hicar_rmse": hicar,
                "equal_station_network_rea_l_rmse": rea_l,
                "equal_station_network_rmse_delta": hicar - rea_l,
                "network_pooled_hicar_rmse": pooled_hicar,
                "network_pooled_rea_l_rmse": pooled_rea_l,
                "network_pooled_rmse_delta": pooled_hicar - pooled_rea_l,
                "network_pooled_normalized_rmse_difference": normalized_difference(pooled_hicar, pooled_rea_l),
                "hicar_correlation": row.get("median_station_hicar_correlation"),
                "rea_l_correlation": row.get("median_station_rea_l_correlation"),
                "hicar_standard_deviation_ratio": row.get("median_station_hicar_standard_deviation_ratio"),
                "rea_l_standard_deviation_ratio": row.get("median_station_rea_l_standard_deviation_ratio")}
        if metric in ERROR_ANATOMY_METRICS:
            item.update(scalar_stats(row, f"seasonal {row['season']}/{metric}", "equal_station_mean_"))
        seasonal_sensitivity.append(item)
        if row["subset"] == "national":
            seasonal.append(item)
    if {(row["season"], row["metric"]) for row in seasonal} != {
        (season, metric) for season in SEASONS for metric in METRICS
    }:
        raise ValueError("national seasonal summaries must contain all headline metrics in all four seasons")
    if {(row["season"], row["metric"], row["population_order"]) for row in seasonal_sensitivity} != {
        (season, metric, population) for season in SEASONS for metric in METRICS for population in (0, 1)
    }:
        raise ValueError("seasonal population sensitivity requires national and four-season-intersection summaries")

    extended_seasonal = []
    for season in SEASONS:
        for metric in EXTENDED_METRICS:
            aggregate = aggregate_evaluator_metric(
                evidence["evaluator_reports"][season], metric
            )
            hicar, rea_l = aggregate["hicar_rmse"], aggregate["rea_l_rmse"]
            extended_seasonal.append({
                "season": season,
                "season_label": SEASON_LABELS[season],
                "metric": metric,
                "metric_label": EXTENDED_METRICS[metric][0],
                "unit": EXTENDED_METRICS[metric][1],
                "metric_order": len(METRICS) + list(EXTENDED_METRICS).index(metric),
                "paired_station_count": aggregate["paired_station_count"],
                "pair_count_total": aggregate["pair_count_total"],
                "hicar_rmse": hicar,
                "rea_l_rmse": rea_l,
                "rmse_delta": hicar - rea_l,
                "normalized_rmse_difference": normalized_difference(hicar, rea_l),
                **{key: value for key, value in aggregate.items()
                   if key not in {"paired_station_count", "pair_count_total", "unit"}},
            })

    for row in seasonal:
        row["season_label"] = SEASON_LABELS[row["season"]]

    lead = []
    for season in SEASONS:
        for row in national["lead_hour_tables"][season]:
            metric = row["metric"]
            if metric not in METRICS or row.get("stratum", "all_sites") != "all_sites":
                continue
            hicar, rea_l = float(row["hicar_rmse"]), float(row["rea_l_rmse"])
            item = {"season": season, "lead_hour": int(row["lead_hour"]),
                    "physical_lead_hour": int(row["physical_lead_hour"]), "metric": metric,
                    "metric_label": METRICS[metric][0], "unit": METRICS[metric][1],
                    "metric_order": list(METRICS).index(metric), "pair_count": int(row["pair_count"]),
                    "hicar_rmse": hicar, "rea_l_rmse": rea_l, "rmse_delta": hicar - rea_l,
                    "normalized_rmse_difference": normalized_difference(hicar, rea_l)}
            if metric in ERROR_ANATOMY_METRICS:
                item.update(scalar_stats(row, f"lead {season}/{item['lead_hour']}/{metric}", ""))
            lead.append(item)
    for season in SEASONS:
        for metric in METRICS:
            hours = [row["lead_hour"] for row in lead if row["season"] == season and row["metric"] == metric]
            expected = expected_lead_hours
            if len(hours) != len(expected) or set(hours) != expected:
                raise ValueError(f"{season}/{metric} lead hours must be exactly {sorted(expected)}; got {sorted(hours)}")
    full_lead = list(lead)
    # Keep the complete-hour validation above, but bound the portable snapshot.
    # Three points per 12-hour segment retain the first post-restart hour,
    # segment midpoint, and endpoint while keeping browser rendering bounded.
    retained_turnover_hours = {1, 6, 12}
    lead = [
        {
            **row,
            "evaluation_segment_index": (row["lead_hour"] - 1) // 12,
            "turnover_relative_hour": (row["lead_hour"] - 1) % 12 + 1,
        }
        for row in lead
        if (row["lead_hour"] - 1) % 12 + 1 in retained_turnover_hours
    ]

    ridge_lead = []
    for season in SEASONS:
        for row in national["lead_hour_tables"][season]:
            stratum = row.get("stratum", "all_sites")
            if row["metric"] != "wind_vector" or stratum not in RIDGE_LEAD_STRATA:
                continue
            hicar, rea_l = float(row["hicar_rmse"]), float(row["rea_l_rmse"])
            hour = int(row["lead_hour"])
            ridge_lead.append({
                "season": season,
                "lead_hour": hour,
                "physical_lead_hour": int(row["physical_lead_hour"]),
                "segment": "first" if hour <= 12 else "restarted",
                "evaluation_segment_index": (hour - 1) // 12,
                "turnover_relative_hour": (hour - 1) % 12 + 1,
                "stratum": stratum,
                "stratum_label": RIDGE_LEAD_STRATA[stratum],
                "pair_count": int(row["pair_count"]),
                "hicar_rmse": hicar,
                "rea_l_rmse": rea_l,
                "rmse_delta": hicar - rea_l,
                "normalized_rmse_difference": normalized_difference(hicar, rea_l),
            })
    missing_ridge = {
        (season, stratum) for season in SEASONS for stratum in RIDGE_LEAD_STRATA
    } - {(row["season"], row["stratum"]) for row in ridge_lead}
    if missing_ridge:
        raise ValueError(f"ridge/high-elevation wind-vector lead evidence is missing: {sorted(missing_ridge)}")
    for season in SEASONS:
        for stratum in RIDGE_LEAD_STRATA:
            hours = [
                row["lead_hour"]
                for row in ridge_lead
                if row["season"] == season and row["stratum"] == stratum
            ]
            expected = expected_lead_hours
            if len(hours) != len(expected) or set(hours) != expected:
                raise ValueError(
                    f"{season}/{stratum} wind-vector lead hours must be exactly "
                    f"{sorted(expected)}; got {sorted(hours)}"
                )
    ridge_lead = [
        row for row in ridge_lead
        if row["turnover_relative_hour"] in retained_turnover_hours
    ]

    station = []
    for row in evidence["station_rows"]:
        metric = row["metric"]
        if metric not in WIND_METRICS:
            continue
        hicar, rea_l = float(row["hicar_rmse"]), float(row["rea_l_rmse"])
        station.append({"season": row["season"], "metric": metric, "metric_label": METRICS[metric][0],
            "unit": METRICS[metric][1], "metric_order": list(METRICS).index(metric),
            "station_key": row["station_key"], "station_elevation_m": float(row["station_elevation_m"]),
            "hicar_elevation_m": float(row["hicar_elevation_m"]),
            "hicar_minus_station_elevation_m": float(row["hicar_elevation_m"]) - float(row["station_elevation_m"]),
            "nearest_cell_distance_km": float(row["nearest_cell_distance_km"]),
            "elevation_class": row["elevation_class"], "terrain_class": row["terrain_class"],
            "terrain_relative_elevation_m": float(row["terrain_relative_elevation_m"]),
            "pair_count": int(float(row["pair_count"])), "hicar_rmse": hicar, "rea_l_rmse": rea_l,
            "rmse_delta": hicar - rea_l, "normalized_rmse_difference": normalized_difference(hicar, rea_l)})
    if any(sum(row["season"] == season and row["metric"] == metric for row in station) < 12
           for season in SEASONS for metric in WIND_METRICS):
        raise ValueError("station results need at least 12 paired sites per season for both wind metrics")

    groups = {}
    for row in station:
        terrain_key = (
            row["season"], row["metric"], "terrain", row["terrain_class"],
            TERRAIN_CLASS_LABELS[row["terrain_class"]],
        )
        groups.setdefault(terrain_key, []).append(row)
        if row["station_elevation_m"] >= 2000.0:
            high_key = (
                row["season"], row["metric"], "elevation",
                "station_elevation_ge_2000m", "High elevation (≥2000 m)",
            )
            groups.setdefault(high_key, []).append(row)
    elevation = []
    for (season, metric, stratification, stratum, stratum_label), rows in groups.items():
        count = len(rows)
        mean_hicar = sum(row["hicar_rmse"] for row in rows) / count
        mean_rea_l = sum(row["rea_l_rmse"] for row in rows) / count
        hicar = math.sqrt(sum(row["hicar_rmse"] ** 2 for row in rows) / count)
        rea_l = math.sqrt(sum(row["rea_l_rmse"] ** 2 for row in rows) / count)
        elevation.append({"season": season, "metric": metric, "metric_label": METRICS[metric][0],
            "unit": METRICS[metric][1], "metric_order": list(METRICS).index(metric),
            "stratification": stratification, "stratum": stratum,
            "stratum_label": stratum_label,
            "paired_station_count": count, "pair_count_total": sum(row["pair_count"] for row in rows),
            "mean_terrain_relative_elevation_m": sum(row["terrain_relative_elevation_m"] for row in rows) / count,
            "primary_rmse_estimand": "equal_station_network_rmse",
            "equal_station_network_hicar_rmse": hicar,
            "equal_station_network_rea_l_rmse": rea_l,
            "equal_station_network_rmse_delta": hicar - rea_l,
            "mean_station_hicar_rmse": mean_hicar,
            "mean_station_rea_l_rmse": mean_rea_l,
            "mean_station_rmse_delta": mean_hicar - mean_rea_l,
            "normalized_rmse_difference": normalized_difference(hicar, rea_l)})

    footprint = []
    for season in SEASONS:
        for site in evidence["footprint_reports"][season]["sites"]:
            for radius in ("0.4", "1"):
                result = site["footprints"][radius]
                nearest, mean, geometry = result["nearest_cell"], result["footprint_mean_vector"], result["geometry"]
                if int(nearest["pair_count"]) != int(mean["pair_count"]):
                    raise ValueError(f"{season}/{site['site_key']}/{radius} footprint pair counts differ")
                if int(nearest["pair_count"]) == 0:
                    continue
                if nearest.get("vector_rmse_m_s") is None or mean.get("vector_rmse_m_s") is None:
                    raise ValueError(
                        f"{season}/{site['site_key']}/{radius} positive-pair footprint lacks RMSE"
                    )
                footprint.append({"season": season, "site_key": site["site_key"],
                    "station_elevation_m": float(site["station_elevation_m"]),
                    "terrain_relative_elevation_m": float(site["terrain_relative_elevation_m"]),
                    "radius_km": float(radius), "pair_count": int(nearest["pair_count"]),
                    "nearest_rmse_m_s": float(nearest["vector_rmse_m_s"]),
                    "footprint_mean_rmse_m_s": float(mean["vector_rmse_m_s"]),
                    "footprint_minus_nearest_rmse_m_s": float(mean["vector_rmse_m_s"]) - float(nearest["vector_rmse_m_s"]),
                    "coverage_fraction": float(geometry["coverage_fraction"]),
                    "actual_cell_count": int(geometry["actual_cell_count"])})
    if len(footprint) < 8:
        raise ValueError("footprint results are too sparse")
    shortwave_summary = []
    shortwave_scores = []
    try:
        shortwave_events = national["shortwave_observation_daylight_only"]["events"]
    except (KeyError, TypeError) as error:
        raise ValueError("national summary lacks daylight shortwave diagnostics") from error
    if set(shortwave_events) != set(SEASONS):
        raise ValueError("daylight shortwave diagnostics must cover all four seasons")
    for season in SEASONS:
        event = shortwave_events[season]
        hicar_statistics = event["hicar_statistics"]
        rea_l_statistics = event["rea_l_statistics"]
        if int(hicar_statistics["count"]) != int(rea_l_statistics["count"]):
            raise ValueError(f"{season} daylight shortwave pair counts differ")
        observation_sd = float(hicar_statistics["observation_standard_deviation"])
        item = {
            "season": SEASON_LABELS[season],
            "pair_count": int(hicar_statistics["count"]),
            "observation_mean_w_m2": float(hicar_statistics["observation_mean"]),
            "observation_standard_deviation_w_m2": observation_sd,
        }
        for model, model_statistics in (
            ("hicar", hicar_statistics), ("rea_l", rea_l_statistics)
        ):
            model_sd = float(model_statistics["model_standard_deviation"])
            item.update({
                f"{model}_mean_w_m2": float(model_statistics["model_mean"]),
                f"{model}_bias_w_m2": float(model_statistics["bias"]),
                f"{model}_mae_w_m2": float(model_statistics["mean_absolute_error"]),
                f"{model}_rmse_w_m2": float(model_statistics["root_mean_squared_error"]),
                f"{model}_centered_rmse_w_m2": float(
                    model_statistics["centered_root_mean_squared_error"]
                ),
                f"{model}_standard_deviation_w_m2": model_sd,
                f"{model}_standard_deviation_ratio": (
                    model_sd / observation_sd if observation_sd > 0.0 else None
                ),
                f"{model}_correlation": model_statistics.get("correlation"),
            })
        if not all(
            math.isfinite(value)
            for key, value in item.items()
            if key not in {
                "season", "hicar_correlation", "rea_l_correlation",
                "hicar_standard_deviation_ratio", "rea_l_standard_deviation_ratio",
            }
        ):
            raise ValueError(f"{season} daylight shortwave diagnostic is nonfinite")
        shortwave_summary.append(item)
        for score_order, (field, label) in enumerate(
            (("bias_w_m2", "Bias"), ("mae_w_m2", "MAE"), ("rmse_w_m2", "RMSE"))
        ):
            hicar_value = item[f"hicar_{field}"]
            rea_l_value = item[f"rea_l_{field}"]
            if field == "bias_w_m2":
                hicar_error, rea_l_error = abs(hicar_value), abs(rea_l_value)
            else:
                hicar_error, rea_l_error = hicar_value, rea_l_value
            shortwave_scores.append({
                "season": SEASON_LABELS[season],
                "season_score_label": f"{label} · {SEASON_LABELS[season]}",
                "score": field,
                "score_label": label,
                "score_order": score_order,
                "hicar_value_w_m2": hicar_value,
                "rea_l_value_w_m2": rea_l_value,
                "improvement": -normalized_difference(hicar_error, rea_l_error),
                "pair_count": item["pair_count"],
            })
    report_seasonal = sorted(
        seasonal + extended_seasonal,
        key=lambda row: (SEASONS.index(row["season"]), row["metric_order"]),
    )
    rmse_matrix = [
        {
            "season": row["season_label"],
            "metric": row["metric"],
            "metric_label": row["metric_label"],
            "unit": row["unit"],
            "paired_station_count": row["paired_station_count"],
            "hicar_rmse": row["hicar_rmse"],
            "rea_l_rmse": row["rea_l_rmse"],
            "normalized_rmse_difference": row["normalized_rmse_difference"],
            "improvement": -row["normalized_rmse_difference"],
            "comparison_label": f"{row['metric_label']} · {row['season_label']}",
        }
        for row in report_seasonal
    ]

    error_scores = []
    score_fields = (
        ("RMSE", "hicar_rmse", "rea_l_rmse"),
        ("MAE", "hicar_mae", "rea_l_mae"),
        ("RMS station bias", "hicar_rms_station_bias", "rea_l_rms_station_bias"),
        ("Centered RMSE", "hicar_centered_rmse", "rea_l_centered_rmse"),
    )
    anatomy_metrics = {
        "temperature_2m_height_adjusted_k",
        "relative_humidity_2m_percent",
        "surface_pressure_height_adjusted_pa",
        "precipitation_interval_kg_m2",
        "global_shortwave_radiation_w_m2",
        "snow_height_m",
        "wind_speed_10m_m_s",
    }
    for row in report_seasonal:
        if row["metric"] not in anatomy_metrics:
            continue
        for score, hicar_field, rea_l_field in score_fields:
            hicar, rea_l = row.get(hicar_field), row.get(rea_l_field)
            if hicar is None or rea_l is None:
                continue
            error_scores.append({
                "season": row["season_label"],
                "metric": row["metric"],
                "metric_label": row["metric_label"],
                "metric_score_label": f"{row['metric_label']} · {score}",
                "score": score,
                "unit": row["unit"],
                "paired_station_count": row["paired_station_count"],
                "hicar_value": hicar,
                "rea_l_value": rea_l,
                "normalized_difference": normalized_difference(hicar, rea_l),
                "improvement": -normalized_difference(hicar, rea_l),
                "comparison_label": (
                    f"{row['metric_label']} · {score} · {row['season_label']}"
                ),
            })
    thermo_metrics = {
        "temperature_2m_height_adjusted_k",
        "relative_humidity_2m_percent",
        "surface_pressure_height_adjusted_pa",
    }
    thermodynamic_error_scores = [
        row for row in error_scores if row["metric"] in thermo_metrics
    ]
    surface_error_scores = [
        row for row in error_scores if row["metric"] not in thermo_metrics
    ]

    national_rows = {
        (row["season"], row["metric"]): row
        for row in national["equal_station_summaries"]
        if row["subset"] == "national" and row["stratum"] == "all_sites"
    }
    structure_rows = []
    structure_labels = {
        "temperature_2m_height_adjusted_k": "2 m temperature",
        "relative_humidity_2m_percent": "2 m relative humidity",
        "surface_pressure_height_adjusted_pa": "Surface pressure",
        "precipitation_interval_kg_m2": "Hourly precipitation",
        "global_shortwave_radiation_w_m2": "Global shortwave radiation",
        "snow_height_m": "Snow height",
        "wind_speed_10m_m_s": "10 m wind speed",
        "u_wind_10m_m_s": "Eastward wind component",
        "v_wind_10m_m_s": "Northward wind component",
    }
    extended_lookup = {
        (row["season"], row["metric"]): row for row in extended_seasonal
    }
    for season in SEASONS:
        for metric, metric_label in structure_labels.items():
            if metric == "snow_height_m":
                row = extended_lookup[(season, metric)]
                hicar_correlation = row.get("hicar_correlation")
                rea_l_correlation = row.get("rea_l_correlation")
                hicar_ratio = row.get("hicar_standard_deviation_ratio")
                rea_l_ratio = row.get("rea_l_standard_deviation_ratio")
                station_count = row["paired_station_count"]
            else:
                row = national_rows[(season, metric)]
                hicar_correlation = row.get("median_station_hicar_correlation")
                rea_l_correlation = row.get("median_station_rea_l_correlation")
                hicar_ratio = row.get("median_station_hicar_standard_deviation_ratio")
                rea_l_ratio = row.get("median_station_rea_l_standard_deviation_ratio")
                station_count = int(row["paired_station_count"])
            if hicar_correlation is not None and rea_l_correlation is not None:
                structure_rows.append({
                    "diagnostic": "Correlation advantage",
                    "season": SEASON_LABELS[season],
                    "metric": metric_label,
                    "paired_station_count": station_count,
                    "hicar_value": float(hicar_correlation),
                    "rea_l_value": float(rea_l_correlation),
                    "advantage": float(hicar_correlation) - float(rea_l_correlation),
                    "improvement": float(hicar_correlation) - float(rea_l_correlation),
                    "comparison_label": f"{metric_label} · {SEASON_LABELS[season]}",
                })
            if hicar_ratio is not None and rea_l_ratio is not None:
                structure_rows.append({
                    "diagnostic": "Variability-distance advantage",
                    "season": SEASON_LABELS[season],
                    "metric": metric_label,
                    "paired_station_count": station_count,
                    "hicar_value": float(hicar_ratio),
                    "rea_l_value": float(rea_l_ratio),
                    "advantage": abs(float(hicar_ratio) - 1.0) - abs(float(rea_l_ratio) - 1.0),
                    "improvement": abs(float(rea_l_ratio) - 1.0) - abs(float(hicar_ratio) - 1.0),
                    "comparison_label": f"{metric_label} · {SEASON_LABELS[season]}",
                })
    correlation_skill = [
        row for row in structure_rows if row["diagnostic"] == "Correlation advantage"
    ]
    variability_skill = [
        row for row in structure_rows
        if row["diagnostic"] == "Variability-distance advantage"
    ]

    rmse_by_metric = {}
    for metric, (label, unit) in REPORT_METRICS.items():
        rows = []
        for row in report_seasonal:
            if row["metric"] != metric:
                continue
            for model, value in (
                ("HICAR", row["hicar_rmse"]),
                ("REA-L-CH1", row["rea_l_rmse"]),
            ):
                rows.append({
                    "season": row["season_label"],
                    "model": model,
                    "rmse": value,
                    "paired_station_count": row["paired_station_count"],
                    "metric_label": label,
                    "unit": unit,
                })
        rmse_by_metric[f"rmse_{metric}"] = rows

    quantity_labels = (
        ("2 m hourly-mean temperature", True, True),
        ("2 m hourly-minimum temperature", False, False),
        ("2 m hourly-maximum temperature", False, False),
        ("2 m relative humidity", True, True),
        ("Station pressure", True, True),
        ("Hourly precipitation", True, True),
        ("10 m wind speed", True, True),
        ("10 m wind direction / vector", True, True),
        ("Global shortwave radiation", True, True),
        ("Snow height", True, True),
    )
    quantity_coverage = [
        {
            "quantity": quantity,
            "hicar": "✓" if hicar_available else "✕",
            "rea_l": "✓" if rea_l_available else "✕",
            "status": (
                "Compared with SwissMetNet"
                if hicar_available and rea_l_available
                else "Not evaluated with a matching hourly model definition"
            ),
        }
        for quantity, hicar_available, rea_l_available in quantity_labels
    ]

    restart_continuity = []
    for season in SEASONS:
        for metric, (metric_label, _unit) in METRICS.items():
            rows = [
                row for row in full_lead
                if row["season"] == season and row["metric"] == metric
            ]
            first_after = [
                row["normalized_rmse_difference"] for row in rows
                if row["lead_hour"] > 1 and (row["lead_hour"] - 1) % 12 == 0
            ]
            interior = [
                row["normalized_rmse_difference"] for row in rows
                if (row["lead_hour"] - 1) % 12 != 0
            ]
            restart_continuity.append({
                "season": SEASON_LABELS[season],
                "metric": metric_label,
                "first_post_restart_median": statistics.median(first_after),
                "within_segment_median": statistics.median(interior),
                "restart_shift": statistics.median(first_after) - statistics.median(interior),
                "improvement": statistics.median(interior) - statistics.median(first_after),
                "comparison_label": f"{metric_label} · {SEASON_LABELS[season]}",
                "restart_boundary_count": len(first_after),
            })

    terrain_wind = [{
        **row,
        "season": SEASON_LABELS[row["season"]],
        "metric_stratum": f"{row['metric_label']} · {row['stratum_label']}",
        "improvement": -row["normalized_rmse_difference"],
        "comparison_label": (
            f"{row['metric_label']} · {row['stratum_label']} · "
            f"{SEASON_LABELS[row['season']]}"
        ),
    } for row in elevation]
    setup_summary = [{
        "horizontal_resolution_m": int(evidence["campaign_evidence"]["domain"]["horizontal_spacing_m"]),
        "seasonal_event_count": len(SEASONS),
        "hours_per_event": int(evidence["campaign_evidence"]["seasonal_campaign"]["events"][0]["integrated_hours"]),
        "spinup_hours": 24,
        "evaluated_hours_per_event": event_pair_count,
        "station_union_count": int(national["coverage"]["station_key_union_count"]),
    }]
    shortwave_structure = []
    for row in shortwave_summary:
        for model, model_label in (("hicar", "HICAR"), ("rea_l", "REA-L-CH1")):
            for diagnostic, field in (
                ("Correlation", "correlation"),
                ("Standard-deviation ratio", "standard_deviation_ratio"),
            ):
                value = row[f"{model}_{field}"]
                if value is not None:
                    shortwave_structure.append({
                        "season": row["season"],
                        "model_diagnostic": f"{model_label} · {diagnostic}",
                        "model": model_label,
                        "diagnostic": diagnostic,
                        "value": value,
                        "pair_count": row["pair_count"],
                    })

    def skill_components(row):
        value = float(row["improvement"])
        return {
            **row,
            "skill_direction": (
                "positive" if value > 0.0
                else "negative" if value < 0.0
                else "neutral"
            ),
            "improvement_positive": value if value > 0.0 else None,
            "improvement_neutral": value if value == 0.0 else None,
            "improvement_negative": value if value < 0.0 else None,
        }

    elevation_bins = (
        ("Below 500 m", float("-inf"), 500.0),
        ("500–1000 m", 500.0, 1000.0),
        ("1000–1500 m", 1000.0, 1500.0),
        ("1500–2000 m", 1500.0, 2000.0),
        ("2000–3000 m", 2000.0, 3000.0),
        ("At least 3000 m", 3000.0, float("inf")),
    )

    def station_elevation_skill(metric):
        rows = []
        for season in SEASONS:
            seasonal_rows = [
                row for row in station
                if row["season"] == season and row["metric"] == metric
            ]
            for bin_label, lower, upper in elevation_bins:
                selected = [
                    row for row in seasonal_rows
                    if lower <= row["station_elevation_m"] < upper
                ]
                if not selected:
                    continue
                improvements = [
                    -row["normalized_rmse_difference"] for row in selected
                ]
                rows.append(skill_components({
                    "season": SEASON_LABELS[season],
                    "elevation_bin": bin_label,
                    "station_count": len(selected),
                    "improvement": statistics.median(improvements),
                    "comparison_label": f"{bin_label} · {SEASON_LABELS[season]}",
                }))
        return rows

    datasets = {
        # Retain the compact analysis datasets used by the reproducible notebook.
        # They are not exposed as table surfaces in the delivered report.
        "seasonal_metrics": seasonal,
        "lead_metrics": lead,
        "ridge_lead_metrics": ridge_lead,
        "station_wind": station,
        "elevation_counts": elevation,
        "setup_summary": setup_summary,
        "quantity_coverage": quantity_coverage,
        "station_wind_speed": station_elevation_skill("wind_speed_10m_m_s"),
        "station_wind_vector": station_elevation_skill("wind_vector"),
        "footprint_wind": [
            {**row, "season": SEASON_LABELS[row["season"]]} for row in footprint
        ],
        "shortwave_summary": shortwave_summary,
        "shortwave_structure": shortwave_structure,
        "shortwave_scores": [skill_components(row) for row in shortwave_scores],
        "seasonal_population_sensitivity": seasonal_sensitivity,
    }
    for season in SEASONS:
        season_label = SEASON_LABELS[season]
        season_key = season.lower()
        datasets[f"rmse_skill_{season_key}"] = [
            skill_components({**row, "panel_label": row["metric_label"]})
            for row in rmse_matrix
            if row["season"] == season_label
        ]
        datasets[f"correlation_skill_{season_key}"] = [
            skill_components({**row, "panel_label": row["metric"]})
            for row in correlation_skill
            if row["season"] == season_label
        ]
        datasets[f"variability_skill_{season_key}"] = [
            skill_components({**row, "panel_label": row["metric"]})
            for row in variability_skill
            if row["season"] == season_label
        ]
        datasets[f"terrain_wind_{season_key}"] = [
            skill_components({**row, "panel_label": row["metric_stratum"]})
            for row in terrain_wind
            if row["season"] == season_label
        ]
        datasets[f"restart_continuity_{season_key}"] = [
            skill_components({**row, "panel_label": row["metric"]})
            for row in restart_continuity
            if row["season"] == season_label
        ]
    error_rows = thermodynamic_error_scores + surface_error_scores
    for panel_key, metric, _label in ERROR_ANATOMY_PANELS:
        metric_rows = [row for row in error_rows if row["metric"] == metric]
        datasets[f"error_rmse_{panel_key}"] = [
            skill_components({
                **row,
                "panel_label": f"{row['season'].split(' ')[0]} · {row['score']}",
            })
            for row in metric_rows
            if row["score"] != "MAE"
        ]
        datasets[f"error_mae_{panel_key}"] = [
            skill_components({**row, "panel_label": row["season"]})
            for row in metric_rows
            if row["score"] == "MAE"
        ]
    datasets.update(rmse_by_metric)
    return datasets


def source(evidence, source_id, key, label, season=None):
    path = evidence["paths"][key] if season is None else evidence["paths"][key][season]
    relative = evidence["relative"][key] if season is None else evidence["relative"][key][season]
    return {"id": source_id, "label": label, "path": relative,
            "query": {"engine": "filesystem", "id": f"sha256:{digest(path)}",
                      "language": path.suffix.lstrip("."), "description": "Reviewed local result file."}}


def _build_legacy_artifact(evidence):
    datasets, assessment = derive_datasets(evidence), evidence["reviewed_assessment"]
    sources = [
        source(evidence, "campaign_file", "campaign_evidence", "Campaign evidence"),
        source(evidence, "geometry_file", "geometry_validation", "Geometry validation"),
        source(evidence, "restart_file", "restart_transition_audit", "Restart transition audit"),
        source(evidence, "national_file", "national_summary", "National station summary"),
        source(evidence, "station_file", "station_season_csv", "Station-season metrics"),
        source(evidence, "assessment_file", "reviewed_assessment", "Analyst-authored assessment"),
    ] + [source(evidence, f"footprint_{season.lower()}_file", "footprint_reports",
                f"{SEASON_LABELS[season]} event footprint diagnostic", season)
         for season in SEASONS]
    used = {
        "seasonal_metrics": ["national_summary.json#equal_station_summaries"],
        "seasonal_population_sensitivity": ["national_summary.json#equal_station_summaries"],
        "lead_metrics": ["national_summary.json#lead_hour_tables"],
        "ridge_lead_metrics": ["national_summary.json#lead_hour_tables"],
        "station_wind": ["station_season_metrics.csv"],
        "elevation_counts": ["station_season_metrics.csv"],
        "footprint_wind": [f"footprint_{season}.json#sites" for season in SEASONS],
        "shortwave_summary": ["national_summary.json#shortwave_observation_daylight_only"],
        "shortwave_structure": ["national_summary.json#shortwave_observation_daylight_only"],
        "shortwave_scores": ["national_summary.json#shortwave_observation_daylight_only"],
    }
    for name in datasets:
        sources.append({"id": f"{name}_query", "label": name.replace("_", " ").title(),
            "path": "build_artifact.py", "query": {"engine": "sqlite", "sql": QUERIES[name],
            "description": "Deterministic selection of reviewed rows.", "language": "sql",
            "tables_used": used[name]}})

    def finding(name, source_id=None):
        item = assessment["findings"][name]
        block = {"id": f"finding_{name}", "type": "markdown",
                 "body": f"## {item['heading']}\n\n{item['body']}"}
        if source_id:
            block["sourceId"] = source_id
        return block

    def encoding(field, label, kind="quantitative", unit=None):
        value = {"field": field, "type": kind, "label": label}
        if unit:
            value["unit"] = unit
        return value

    charts = [
        {"id": "seasonal_metrics", "title": "Seasonal equal-station network RMSE difference",
         "subtitle": "sqrt(mean station MSE); signed improvement is positive for HICAR and negative for REA-L-CH1",
         "type": "bar", "dataset": "seasonal_metrics", "sourceId": "seasonal_metrics_query",
         "encodings": {"x": encoding("season", "Season", "ordinal"),
             "y": encoding("normalized_rmse_difference", "Normalized RMSE difference"),
             "facet": encoding("metric_label", "Metric", "nominal"),
             "tooltip": [encoding("paired_station_count", "Paired stations"),
                         encoding("mean_station_hicar_rmse", "Mean station HICAR RMSE"),
                         encoding("network_pooled_hicar_rmse", "Pair-pooled HICAR RMSE"),
                         encoding("unit", "Native unit", "text")]}},
        {"id": "lead_metrics", "title": "Normalized RMSE difference by selected lead hour and metric",
         "subtitle": "First post-restart hour plus hours 6 and 12 of every segment; lead remains confounded with valid time",
         "type": "line", "dataset": "lead_metrics", "sourceId": "lead_metrics_query",
         "encodings": {"x": encoding("lead_hour", "Lead hour", unit="h"),
             "y": encoding("normalized_rmse_difference", "Normalized RMSE difference"),
             "color": encoding("season", "Season", "nominal"),
             "facet": encoding("metric_label", "Metric", "nominal"),
             "tooltip": [encoding("pair_count", "Paired observations"),
                         encoding("physical_lead_hour", "Physical simulation lead", unit="h"),
                         encoding("unit", "Native unit", "text")]}},
        {"id": "ridge_lead_metrics", "title": "Ridge/high-elevation wind-vector skill across evaluated lead hours",
         "subtitle": "Twelve-hour restart boundaries occur at leads 12, 24, ...; lead 13 is the first output after the first boundary",
         "type": "line", "dataset": "ridge_lead_metrics", "sourceId": "ridge_lead_metrics_query",
         "encodings": {"x": encoding("lead_hour", "Lead hour", unit="h"),
             "y": encoding("normalized_rmse_difference", "Normalized RMSE difference"),
             "color": encoding("stratum_label", "Spatial stratum", "nominal"),
             "facet": encoding("season", "Season", "nominal"),
             "tooltip": [encoding("pair_count", "Paired observations"),
                         encoding("physical_lead_hour", "Physical simulation lead", unit="h"),
                         encoding("segment", "Segment", "text"),
                         encoding("hicar_rmse", "HICAR vector RMSE", unit="m s^-1"),
                         encoding("rea_l_rmse", "REA-L vector RMSE", unit="m s^-1")]}},
        {"id": "station_wind", "title": "Station wind skill difference by elevation",
         "subtitle": "Wind speed and vector RMSE; one point per eligible station-season",
         "type": "scatter", "dataset": "station_wind", "sourceId": "station_wind_query",
         "encodings": {"x": encoding("station_elevation_m", "Station elevation", unit="m"),
             "y": encoding("normalized_rmse_difference", "Normalized RMSE difference"),
             "color": encoding("season", "Season", "nominal"),
             "facet": encoding("metric_label", "Wind metric", "nominal"),
             "tooltip": [encoding("pair_count", "Paired observations"),
                         encoding("hicar_minus_station_elevation_m", "HICAR minus station elevation", unit="m"),
                         encoding("nearest_cell_distance_km", "Nearest-cell distance", unit="km"),
                         encoding("terrain_class", "Terrain class", "text"),
                         encoding("terrain_relative_elevation_m", "Terrain-relative elevation", unit="m")]}},
        {"id": "footprint_wind", "title": "Selected-site nearest-cell and footprint-mean vector RMSE",
         "subtitle": "400 m and 1 km neighborhoods; nearest cell remains the primary score",
         "type": "scatter", "dataset": "footprint_wind", "sourceId": "footprint_wind_query",
         "encodings": {"x": encoding("nearest_rmse_m_s", "Nearest-cell RMSE", unit="m s^-1"),
             "y": encoding("footprint_mean_rmse_m_s", "Footprint-mean RMSE", unit="m s^-1"),
             "color": encoding("radius_km", "Radius (km)", "nominal"),
             "tooltip": [encoding("season", "Season", "nominal"),
                         encoding("site_key", "Station", "text"),
                         encoding("pair_count", "Paired observations"),
                         encoding("terrain_relative_elevation_m", "Terrain-relative elevation", unit="m")]}},
        {"id": "shortwave_scores", "title": "Daylight global-shortwave scores against SwissMetNet",
         "subtitle": "HICAR only; native REA-L has no staged matching field and is excluded from added-value ranking",
         "type": "bar", "dataset": "shortwave_scores", "sourceId": "shortwave_scores_query",
         "encodings": {"x": encoding("season", "Season", "ordinal"),
             "y": encoding("value_w_m2", "Score", unit="W m^-2"),
             "color": encoding("score_label", "Score", "nominal"),
             "tooltip": [encoding("pair_count", "Daylight pairs"),
                         encoding("score_label", "Score", "nominal")]}},
    ]

    def columns(*pairs):
        return [{"field": field, "label": label} for field, label in pairs]

    tables = [
        {"id": "seasonal_table", "title": "Seasonal headline metrics, native units",
         "subtitle": "Equal-station network RMSE is primary; mean-station and pair-pooled RMSE are sensitivities",
         "dataset": "seasonal_metrics", "sourceId": "seasonal_metrics_query", "density": "compact",
         "defaultSort": {"field": "season", "direction": "asc"},
         "columns": columns(("season", "Season"), ("metric_label", "Metric"), ("unit", "Unit"),
             ("paired_station_count", "Paired stations"),
             ("hicar_rmse", "Equal-station network HICAR RMSE"),
             ("rea_l_rmse", "Equal-station network REA-L RMSE"),
             ("hicar_mae", "Equal-station mean HICAR MAE"),
             ("rea_l_mae", "Equal-station mean REA-L MAE"),
             ("hicar_rms_station_bias", "HICAR RMS station bias"),
             ("rea_l_rms_station_bias", "REA-L RMS station bias"),
             ("hicar_centered_rmse", "HICAR within-station centered RMSE"),
             ("rea_l_centered_rmse", "REA-L within-station centered RMSE"),
             ("mean_station_hicar_rmse", "Mean station HICAR RMSE"),
             ("mean_station_rea_l_rmse", "Mean station REA-L RMSE"),
             ("network_pooled_hicar_rmse", "Pair-pooled HICAR RMSE"),
             ("network_pooled_rea_l_rmse", "Pair-pooled REA-L RMSE"),
             ("hicar_bias", "HICAR bias"),
             ("rea_l_bias", "REA-L bias"), ("hicar_model_mean", "HICAR mean"),
             ("rea_l_model_mean", "REA-L mean"),
             ("hicar_observation_mean", "Obs mean (HICAR pairs)"),
             ("rea_l_observation_mean", "Obs mean (REA-L pairs)"))},
        {"id": "population_table", "title": "Seasonal station-population sensitivity",
         "subtitle": "All season-eligible stations alongside each metric's exact four-season eligible intersection",
         "dataset": "seasonal_population_sensitivity", "sourceId": "seasonal_population_sensitivity_query", "density": "compact",
         "defaultSort": {"field": "season", "direction": "asc"},
         "columns": columns(("season", "Season"), ("metric_label", "Metric"),
             ("population", "Station population"), ("paired_station_count", "Paired stations"),
             ("hicar_rmse", "Equal-station network HICAR RMSE"),
             ("rea_l_rmse", "Equal-station network REA-L RMSE"),
             ("normalized_rmse_difference", "Equal-station network normalized difference"),
             ("mean_station_hicar_rmse", "Mean station HICAR RMSE"),
             ("mean_station_rea_l_rmse", "Mean station REA-L RMSE"),
             ("network_pooled_hicar_rmse", "Pair-pooled HICAR RMSE"),
             ("network_pooled_rea_l_rmse", "Pair-pooled REA-L RMSE"),
             ("network_pooled_normalized_rmse_difference", "Pair-pooled normalized difference"))},
        {"id": "elevation_table", "title": "Wind skill by independent terrain and high-elevation strata",
         "subtitle": "Valley/neutral/ridge and >=2000 m groups are not crossed; >=3000 m sites remain named station evidence",
         "dataset": "elevation_counts", "sourceId": "elevation_counts_query", "density": "compact",
         "defaultSort": {"field": "season", "direction": "asc"},
         "columns": columns(("season", "Season"), ("metric_label", "Metric"),
             ("stratification", "Stratification"), ("stratum_label", "Stratum"),
             ("paired_station_count", "Paired stations"), ("pair_count_total", "Valid pairs"),
             ("mean_terrain_relative_elevation_m", "Mean terrain-relative elevation (m)"),
             ("equal_station_network_hicar_rmse", "Equal-station network HICAR RMSE"),
             ("equal_station_network_rea_l_rmse", "Equal-station network REA-L RMSE"),
             ("mean_station_hicar_rmse", "Mean station HICAR RMSE"),
             ("mean_station_rea_l_rmse", "Mean station REA-L RMSE"))},
        {"id": "footprint_table", "title": "Selected-site footprint sensitivity detail",
         "dataset": "footprint_wind", "sourceId": "footprint_wind_query", "density": "compact",
         "defaultSort": {"field": "season", "direction": "asc"},
         "columns": columns(("season", "Season"), ("site_key", "Station"),
             ("station_elevation_m", "Station elevation (m)"),
             ("terrain_relative_elevation_m", "Terrain-relative elevation (m)"),
             ("radius_km", "Radius (km)"), ("pair_count", "Paired observations"),
             ("nearest_rmse_m_s", "Nearest RMSE"),
             ("footprint_mean_rmse_m_s", "Footprint mean RMSE"))},
        {"id": "shortwave_table", "title": "Daylight global-shortwave diagnostic",
         "subtitle": "HICAR and REA-L-CH1 versus SwissMetNet on exact common triplets",
         "dataset": "shortwave_summary", "sourceId": "shortwave_summary_query", "density": "spacious",
         "defaultSort": {"field": "season", "direction": "asc"},
         "columns": columns(("season", "Season"), ("pair_count", "Daylight pairs"),
             ("hicar_mean_w_m2", "HICAR mean (W m^-2)"),
             ("observation_mean_w_m2", "Observation mean (W m^-2)"),
             ("bias_w_m2", "Bias (W m^-2)"), ("mae_w_m2", "MAE (W m^-2)"),
             ("rmse_w_m2", "RMSE (W m^-2)"),
             ("centered_rmse_w_m2", "Centered RMSE (W m^-2)"),
             ("standard_deviation_ratio", "HICAR/obs SD ratio"),
             ("correlation", "Correlation"))},
    ]
    assessment_method = evidence["national_summary"]["method"]
    coverage = evidence["national_summary"]["coverage"]
    def bullets(values):
        return "\n".join(f"- {value}" for value in values)
    blocks = [
        {"id": "title", "type": "markdown", "body": f"# {TITLE}"},
        {"id": "summary", "type": "markdown", "sourceId": "assessment_file",
         "body": f"## Technical summary\n\n**Analyst assessment: {assessment['readiness_status'].replace('_', ' ')}.** {assessment['technical_summary']}"},
        finding("seasonal_skill", "national_file"),
        {"id": "seasonal_chart", "type": "chart", "chartId": "seasonal_metrics"},
        {"id": "seasonal_table_block", "type": "table", "tableId": "seasonal_table"},
        {"id": "population_table_block", "type": "table", "tableId": "population_table"},
        finding("shortwave", "national_file"),
        {"id": "shortwave_chart", "type": "chart", "chartId": "shortwave_scores"},
        {"id": "shortwave_table_block", "type": "table", "tableId": "shortwave_table"},
        finding("lead_time", "national_file"),
        {"id": "lead_chart", "type": "chart", "chartId": "lead_metrics"},
        {"id": "ridge_lead_chart", "type": "chart", "chartId": "ridge_lead_metrics"},
        finding("elevation_wind", "station_file"),
        {"id": "station_chart", "type": "chart", "chartId": "station_wind"},
        {"id": "elevation_table_block", "type": "table", "tableId": "elevation_table"},
        finding("footprint_sensitivity"),
        {"id": "footprint_chart", "type": "chart", "chartId": "footprint_wind"},
        {"id": "footprint_table_block", "type": "table", "tableId": "footprint_table"},
        finding("inputs_and_grid"), finding("restart", "restart_file"),
        {"id": "scope", "type": "markdown", "sourceId": "national_file",
         "body": f"## Scope, comparison basis, and definitions\n\nThe four reports contain {coverage['station_key_union_count']} distinct SwissMetNet keys, but eligibility is metric- and season-specific; every result therefore carries its own paired-station or paired-observation count. Primary seasonal summaries use every eligible station available in that season. The exact four-season key intersection is reported separately as a station-population sensitivity. Normalized RMSE difference is (HICAR - REA-L)/(HICAR + REA-L); negative values favor HICAR."},
        {"id": "methods", "type": "markdown", "sourceId": "national_file",
         "body": f"## Validation and aggregation design\n\n**Station grain.** {assessment_method['station_grain']}.\n\n**Pairing.** {assessment_method['pairing_rule']}\n\n**Aggregation.** {assessment_method['aggregation']}\n\n**Lead hours.** {assessment_method['lead_hour_aggregation']} The first ending-hour score is evaluation lead 1 because evaluation lead 0 initializes the REA-L interval baseline. Lead hour remains confounded with valid time, diurnal phase, and event evolution.\n\nFootprint means diagnose point-to-grid sensitivity and do not replace the nearest-cell score."},
        {"id": "limitations", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Limitations and uncertainty\n\n" + bullets(assessment["limitations"])},
        {"id": "next", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Recommended next steps\n\n" + bullets(assessment["recommended_next_steps"])},
        {"id": "questions", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Further questions\n\n" + bullets(assessment["further_questions"])},
    ]
    manifest_sources = [{key: item[key] for key in ("id", "label", "path")} for item in sources]
    return {"surface": "report", "manifest": {"version": 1, "surface": "report",
        "title": TITLE, "description": "Technical assessment of national 200 m HICAR downscaling.",
        "generatedAt": evidence["generated_at"], "cards": [], "charts": charts, "tables": tables,
        "sources": manifest_sources, "blocks": blocks}, "snapshot": {"version": 1,
        "generatedAt": evidence["generated_at"], "status": "ready", "datasets": datasets,
        "accessIssues": []}, "sources": sources}


def build_artifact(evidence):
    """Build a graphics-first meteorological quality assessment."""
    analysis_datasets = derive_datasets(evidence)
    notebook_only_datasets = {
        "seasonal_metrics",
        "lead_metrics",
        "ridge_lead_metrics",
        "station_wind",
        "elevation_counts",
        "setup_summary",
        "station_wind_speed",
        "station_wind_vector",
        "seasonal_population_sensitivity",
    }
    datasets = {
        name: rows
        for name, rows in analysis_datasets.items()
        if name not in notebook_only_datasets
    }
    if len(datasets) > 50:
        raise ValueError(
            f"portable report snapshot exceeds the 50-dataset bound: {len(datasets)}"
        )
    assessment = evidence["reviewed_assessment"]
    sources = [
        source(evidence, "campaign_file", "campaign_evidence", "Campaign evidence"),
        source(evidence, "geometry_file", "geometry_validation", "Geometry validation"),
        source(evidence, "restart_file", "restart_transition_audit", "Restart transition audit"),
        source(evidence, "national_file", "national_summary", "National station summary"),
        source(evidence, "station_file", "station_season_csv", "Station-season metrics"),
        source(evidence, "assessment_file", "reviewed_assessment", "Analyst-authored assessment"),
    ]
    sources += [
        source(evidence, f"footprint_{season.lower()}_file", "footprint_reports",
               f"{SEASON_LABELS[season]} event footprint diagnostic", season)
        for season in SEASONS
    ]
    sources += [
        source(evidence, f"evaluator_{season.lower()}_file", "evaluator_reports",
               f"{SEASON_LABELS[season]} event station evaluator", season)
        for season in SEASONS
    ]
    dataset_inputs = {
        "seasonal_metrics": ["national_summary.json#equal_station_summaries"],
        "lead_metrics": ["national_summary.json#lead_hour_tables"],
        "ridge_lead_metrics": ["national_summary.json#lead_hour_tables"],
        "station_wind": ["station_season_metrics.csv"],
        "elevation_counts": ["station_season_metrics.csv"],
        "setup_summary": ["campaign_evidence.json"],
        "quantity_coverage": ["SwissMetNet observation inventory", "evaluator_*.json"],
        "station_wind_speed": ["station_season_metrics.csv"],
        "station_wind_vector": ["station_season_metrics.csv"],
        "footprint_wind": ["footprint_*.json#sites"],
        "shortwave_summary": ["national_summary.json#shortwave_observation_daylight_only"],
        "shortwave_structure": ["national_summary.json#shortwave_observation_daylight_only"],
        "shortwave_scores": ["national_summary.json#shortwave_observation_daylight_only"],
        "seasonal_population_sensitivity": ["national_summary.json#equal_station_summaries"],
    }
    for season in SEASONS:
        season_key = season.lower()
        dataset_inputs[f"rmse_skill_{season_key}"] = [
            "national_summary.json#equal_station_summaries",
            "evaluator_*.json#site_metrics",
        ]
        dataset_inputs[f"correlation_skill_{season_key}"] = [
            "national_summary.json#equal_station_summaries",
            "evaluator_*.json#site_metrics",
        ]
        dataset_inputs[f"variability_skill_{season_key}"] = [
            "national_summary.json#equal_station_summaries",
            "evaluator_*.json#site_metrics",
        ]
        dataset_inputs[f"terrain_wind_{season_key}"] = [
            "station_season_metrics.csv"
        ]
        dataset_inputs[f"restart_continuity_{season_key}"] = [
            "national_summary.json#lead_hour_tables"
        ]
    for panel_key, metric, _label in ERROR_ANATOMY_PANELS:
        inputs = (
            ["evaluator_*.json#site_metrics"]
            if metric in EXTENDED_METRICS
            else ["national_summary.json#equal_station_summaries"]
        )
        dataset_inputs[f"error_rmse_{panel_key}"] = inputs
        dataset_inputs[f"error_mae_{panel_key}"] = inputs
    for metric in REPORT_METRICS:
        dataset_inputs[f"rmse_{metric}"] = (
            ["evaluator_*.json#site_metrics"]
            if metric in EXTENDED_METRICS
            else ["national_summary.json#equal_station_summaries"]
        )
    for name in datasets:
        source_label = name.replace("_", " ").title()
        for season, event_label in SEASON_LABELS.items():
            source_label = source_label.replace(
                season.title(), f"{event_label} Event"
            )
        sources.append({
            "id": f"{name}_query",
            "label": source_label,
            "path": "build_artifact.py",
            "query": {
                "engine": "snapshot",
                "language": "sql",
                "sql": f"SELECT * FROM {name}",
                "description": "Select the deterministic graphics-ready snapshot relation produced from reviewed station evidence.",
                "tables_used": dataset_inputs[name],
            },
        })

    def encoding(field, label, kind="quantitative", unit=None):
        value = {"field": field, "type": kind, "label": label}
        if unit:
            value["unit"] = unit
        return value

    visual_surface = {
        "viewMode": "visualization",
        "showControls": False,
        "interactiveLegend": True,
    }

    def comparison_chart(chart_id, title, subtitle, dataset, unit):
        return {
            "id": chart_id,
            "title": title,
            "subtitle": f"{subtitle}; RMSE unit: {unit}",
            "type": "bar",
            "intent": "comparison",
            "question": f"How do HICAR and REA-L-CH1 compare for {title.lower()}?",
            "rationale": "Grouped seasonal bars preserve native units and make the model baseline explicit.",
            "comparisonContext": {
                "baseline": "REA-L-CH1",
                "grain": "equal-station seasonal network",
                "unit": unit,
            },
            "dataset": dataset,
            "sourceId": f"{dataset}_query",
            "encodings": {
                "x": encoding("season", "Eight-day event", "ordinal"),
                "y": encoding(
                    "rmse", f"Equal-station network RMSE ({unit})", unit=unit
                ),
                "color": encoding("model", "Model", "nominal"),
                "tooltip": [
                    encoding("paired_station_count", "Paired stations"),
                ],
            },
            "labels": {"values": "auto"},
            "legend": {"position": "bottom", "sort": "spec", "title": "Model"},
            "settings": {
                "categoryLabelPolicy": "wrap",
                "groupMode": "grouped",
                "showValues": True,
                "sort": "none",
            },
            "palette": {"kind": "categorical"},
            "layout": "full",
            "surface": visual_surface,
        }

    def skill_bar_chart(chart_id, title, subtitle, dataset, category_field,
                        category_label, value_field="improvement"):
        if value_field != "improvement":
            raise ValueError("signed skill charts require the canonical improvement field")
        return {
            "id": chart_id,
            "title": title,
            "subtitle": (
                f"{subtitle}. Positive/green = HICAR improvement; zero = neutral; "
                "negative/red = HICAR degradation; neutral has no colored fill, and the signed axis shows the full value range"
            ),
            "type": "horizontalBar",
            "intent": "comparison",
            "question": f"Where does HICAR improve or degrade in {title.lower()}?",
            "rationale": (
                "A signed horizontal bar chart provides an explicit numeric scale, "
                "keeps long meteorological labels readable, and applies one "
                "green-neutral-red convention throughout the report."
            ),
            "comparisonContext": {
                "baseline": "REA-L-CH1",
                "normalization": "positive values favor HICAR",
                "grain": "equal-station seasonal comparison",
            },
            "dataset": dataset,
            "sourceId": f"{dataset}_query",
            "encodings": {
                "x": encoding(category_field, category_label, "ordinal"),
                "y": encoding(
                    "improvement",
                    "HICAR improvement relative to REA-L-CH1",
                ),
                "tooltip": [
                    encoding("skill_direction", "Result", "nominal"),
                ],
            },
            "labels": {"values": "auto"},
            "legend": {
                "position": "bottom",
                "sort": "spec",
                "title": "Comparison with REA-L-CH1",
            },
            "settings": {
                "categoryLabelPolicy": "wrap",
                "showValues": True,
                "sort": "none",
            },
            "palette": {"kind": "diverging", "midpoint": 0},
            "referenceLines": [{
                "axis": "x", "value": 0, "label": "Neutral",
                "color": "neutral", "lineStyle": "solid",
            }],
            "layout": "full",
            "surface": visual_surface,
        }

    seasonal_rmse_charts = [
        skill_bar_chart(
            f"rmse_skill_{season.lower()}",
            f"RMSE skill — {SEASON_LABELS[season]}",
            "Normalized improvement = (REA-L RMSE - HICAR RMSE)/(HICAR RMSE + REA-L RMSE)",
            f"rmse_skill_{season.lower()}",
            "panel_label",
            "Meteorological quantity",
        )
        for season in SEASONS
    ]
    error_rmse_charts = [
        skill_bar_chart(
            f"error_rmse_{panel_key}",
            f"{label}: RMSE anatomy relative to REA-L-CH1",
            "Each eight-day event shows total RMSE, RMS station bias, and centered RMSE",
            f"error_rmse_{panel_key}",
            "panel_label",
            "Eight-day event and RMSE component",
        )
        for panel_key, _metric, label in ERROR_ANATOMY_PANELS
    ]
    error_mae_charts = [
        skill_bar_chart(
            f"error_mae_{panel_key}",
            f"{label}: MAE relative to REA-L-CH1",
            "Mean absolute error is shown separately from the RMSE-based diagnostics",
            f"error_mae_{panel_key}",
            "panel_label",
            "Eight-day event",
        )
        for panel_key, _metric, label in ERROR_ANATOMY_PANELS
    ]
    thermodynamic_rmse_charts = error_rmse_charts[:3]
    thermodynamic_mae_charts = error_mae_charts[:3]
    surface_rmse_charts = error_rmse_charts[3:]
    surface_mae_charts = error_mae_charts[3:]
    correlation_charts = [
        skill_bar_chart(
            f"correlation_skill_{season.lower()}",
            f"Temporal-correlation skill — {SEASON_LABELS[season]}",
            "Improvement = HICAR median station correlation minus REA-L-CH1",
            f"correlation_skill_{season.lower()}",
            "panel_label",
            "Meteorological quantity",
        )
        for season in SEASONS
    ]
    variability_charts = [
        skill_bar_chart(
            f"variability_skill_{season.lower()}",
            f"Observed-variability skill — {SEASON_LABELS[season]}",
            "Improvement is the reduction in absolute distance of the model/observed standard-deviation ratio from 1",
            f"variability_skill_{season.lower()}",
            "panel_label",
            "Meteorological quantity",
        )
        for season in SEASONS
    ]
    terrain_charts = [
        skill_bar_chart(
            f"terrain_wind_{season.lower()}",
            f"Wind skill by terrain group — {SEASON_LABELS[season]}",
            "Normalized RMSE improvement for each equal-station terrain or high-elevation group",
            f"terrain_wind_{season.lower()}",
            "panel_label",
            "Wind quantity and station group",
        )
        for season in SEASONS
    ]
    restart_charts = [
        skill_bar_chart(
            f"restart_continuity_{season.lower()}",
            f"Skill shift at restart transitions — {SEASON_LABELS[season]}",
            "Within-segment median skill minus first-post-restart median skill; values near zero indicate no broad jump",
            f"restart_continuity_{season.lower()}",
            "panel_label",
            "Meteorological quantity",
        )
        for season in SEASONS
    ]

    charts = [
        *seasonal_rmse_charts,
        comparison_chart(
            "temperature_rmse", "2 m temperature RMSE", "Height-adjusted hourly means; lower is better",
            "rmse_temperature_2m_height_adjusted_k", "K",
        ),
        comparison_chart(
            "humidity_rmse", "2 m relative-humidity RMSE", "Hourly means; lower is better",
            "rmse_relative_humidity_2m_percent", "%",
        ),
        comparison_chart(
            "pressure_rmse", "Surface-pressure RMSE", "Elevation-adjusted station pressure; lower is better",
            "rmse_surface_pressure_height_adjusted_pa", "Pa",
        ),
        *thermodynamic_rmse_charts,
        *thermodynamic_mae_charts,
        comparison_chart(
            "precipitation_rmse", "Hourly-precipitation RMSE", "Ending-hour accumulation; lower is better",
            "rmse_precipitation_interval_kg_m2", "kg m^-2 h^-1",
        ),
        comparison_chart(
            "shortwave_rmse", "Global-shortwave RMSE", "Ending-hour mean of direct plus diffuse surface shortwave; lower is better",
            "rmse_global_shortwave_radiation_w_m2", "W m^-2",
        ),
        comparison_chart(
            "snow_rmse", "Snow-height RMSE", "31 snow-reporting stations; lower is better",
            "rmse_snow_height_m", "m",
        ),
        *surface_rmse_charts,
        *surface_mae_charts,
        comparison_chart(
            "wind_speed_rmse", "10 m wind-speed RMSE", "Scalar hourly wind speed; lower is better",
            "rmse_wind_speed_10m_m_s", "m s^-1",
        ),
        comparison_chart(
            "wind_vector_rmse", "10 m wind-vector RMSE", "Earth-relative vector error; lower is better",
            "rmse_wind_vector", "m s^-1",
        ),
        comparison_chart(
            "wind_direction_rmse", "10 m wind-direction RMSE", "Circular error, evaluated only when observed speed is at least 2.5 m s^-1; lower is better",
            "rmse_wind_direction", "degrees",
        ),
        *correlation_charts,
        *variability_charts,
        skill_bar_chart(
            "shortwave_scores",
            "Daylight global-shortwave skill relative to REA-L-CH1",
            "Normalized improvement in absolute bias, MAE, and RMSE on the same finite daylight station-hours",
            "shortwave_scores", "season_score_label", "Score and season",
        ),
        {
            "id": "shortwave_structure",
            "title": "Daylight shortwave timing and variability",
            "subtitle": "Correlation and model/observed standard-deviation ratio for HICAR and REA-L-CH1; values closer to 1 are better",
            "type": "line",
            "intent": "comparison",
            "question": "How do HICAR and REA-L-CH1 reproduce observed shortwave timing and variability?",
            "rationale": "Both unitless diagnostics share an ideal value of one and are shown across ordered seasons.",
            "dataset": "shortwave_structure",
            "sourceId": "shortwave_structure_query",
            "encodings": {
                "x": encoding("season", "Eight-day event", "ordinal"),
                "y": encoding("value", "Unitless score (ideal = 1)"),
                "color": encoding("model_diagnostic", "Model and diagnostic", "nominal"),
                "tooltip": [encoding("pair_count", "Daylight station-hour pairs")],
            },
            "settings": {"showPoints": "always", "showValues": True, "sort": "none"},
            "labels": {"values": "all"},
            "legend": {"position": "bottom", "sort": "spec"},
            "palette": {"kind": "identity"},
            "referenceLines": [{"axis": "y", "value": 1, "label": "Ideal", "color": "neutral", "lineStyle": "dashed"}],
            "layout": "full",
            "surface": visual_surface,
        },
        *terrain_charts,
        {
            "id": "footprint_wind",
            "title": "Effect of neighborhood averaging on vector-wind RMSE",
            "subtitle": "Each point is one selected station-season at 400 m or 1 km radius; negative values mean the neighborhood average lowers RMSE",
            "type": "scatter",
            "intent": "relationship",
            "question": "Would neighborhood averaging materially change the point-station wind conclusion?",
            "rationale": "Plotting the RMSE change against the original nearest-cell error makes the zero-effect reference explicit.",
            "dataset": "footprint_wind",
            "sourceId": "footprint_wind_query",
            "encodings": {
                "x": encoding("nearest_rmse_m_s", "Nearest-cell vector RMSE", unit="m s^-1"),
                "y": encoding("footprint_minus_nearest_rmse_m_s", "Neighborhood minus nearest-cell RMSE", unit="m s^-1"),
                "color": encoding("radius_km", "Neighborhood radius (km)", "nominal"),
                "tooltip": [
                    encoding("season", "Season", "nominal"),
                    encoding("site_key", "Station", "text"),
                    encoding("pair_count", "Paired hours"),
                    encoding("terrain_relative_elevation_m", "Terrain-relative elevation", unit="m"),
                ],
            },
            "palette": {"kind": "categorical"},
            "referenceLines": [{"axis": "y", "value": 0, "label": "No neighborhood effect", "color": "neutral"}],
            "layout": "full",
            "surface": visual_surface,
        },
        *restart_charts,
    ]

    cards = []
    tables = [{
        "id": "quantity_coverage",
        "title": "SwissMetNet quantities included in the assessment",
        "subtitle": "✓ = evaluated against SwissMetNet; ✕ = no matching hourly model definition",
        "dataset": "quantity_coverage",
        "sourceId": "quantity_coverage_query",
        "density": "spacious",
        "defaultSort": {"field": "quantity", "direction": "asc"},
        "columns": [
            {"field": "quantity", "label": "SwissMetNet quantity"},
            {"field": "hicar", "label": "HICAR"},
            {"field": "rea_l", "label": "REA-L-CH1"},
            {"field": "status", "label": "Assessment status"},
        ],
    }]

    def finding(name, source_id=None):
        item = assessment["findings"][name]
        block = {"id": f"finding_{name}", "type": "markdown",
                 "body": f"## {item['heading']}\n\n{item['body']}"}
        if source_id:
            block["sourceId"] = source_id
        return block

    method = evidence["national_summary"]["method"]
    coverage = evidence["national_summary"]["coverage"]

    def bullets(values):
        return "\n".join(f"- {value}" for value in values)

    def chart_blocks(prefix, chart_specs):
        return [
            {"id": f"{prefix}_{chart['id']}", "type": "chart", "chartId": chart["id"]}
            for chart in chart_specs
        ]

    def paired_chart_blocks(prefix, rmse_specs, mae_specs):
        blocks = []
        for rmse_chart, mae_chart in zip(rmse_specs, mae_specs, strict=True):
            blocks.extend(chart_blocks(prefix, [rmse_chart, mae_chart]))
        return blocks

    blocks = [
        {"id": "title", "type": "markdown", "body": f"# {TITLE}"},
        {"id": "summary", "type": "markdown", "sourceId": "assessment_file",
         "body": f"## Executive summary\n\n**Overall assessment: {assessment['readiness_status'].replace('_', ' ')}.** {assessment['technical_summary']}"},
        {"id": "simulation_explainer", "type": "markdown", "sourceId": "campaign_file",
         "body": "## What was simulated and what the comparison means\n\nHICAR is a high-resolution atmospheric model driven here by hourly fields from **REA-L-CH1**, MeteoSwiss's approximately 1 km regional reanalysis. Temperature, humidity, pressure, wind, sea/lake surface temperature, and three-dimensional atmospheric structure were remapped onto a **200 m Alpine terrain grid**. HICAR then evolved winds, temperature, moisture, clouds, precipitation, radiation, and land-surface exchange on that finer terrain. Four independent eight-day cases represent winter, spring, summer, and fall. The first 24 hours of each case are spin-up and are excluded; the remaining seven days are compared with SwissMetNet observations.\n\nThe grid contains 1431 × 2061 cells and 80 terrain-following levels, with a nominal lowest level at 20 m and a 12 km model top. Simulations were split into 12-hour segments with verified restart handoffs. The fixed-alpha wind projection was selected after a dynamic-alpha variant produced nonphysical Alpine wind spikes. Sx/TPI is a terrain-exposure adjustment that reduces near-surface wind in sheltered fine-scale topography; it does not create wind acceleration.\n\nEvery paired HICAR-versus-REA-L graphic uses the same observations and eligible station population. Therefore it answers a direct added-value question: **did running HICAR at 200 m reduce the station error relative to using REA-L-CH1 itself?**"},
        finding("inputs_and_grid", "campaign_file"),
        {"id": "coverage_explainer", "type": "markdown",
         "body": "## Which SwissMetNet quantities are assessed\n\nThe staged station data contain hourly mean, minimum, and maximum 2 m temperature; relative humidity; pressure; precipitation; wind speed and direction; global shortwave radiation; and snow height. The report evaluates every quantity for which the model output and station definition can be matched. Temperature minima and maxima remain outside the score set because the saved 10-minute HICAR output was not aggregated to the exact SwissMetNet hourly-extreme definition. REA-L-CH1 global shortwave is reconstructed from the archived running means of direct and diffuse downward surface shortwave, then compared on the same ending-hour station triplets as HICAR."},
        {"id": "coverage_table", "type": "table", "tableId": "quantity_coverage"},
        finding("seasonal_skill", "national_file"),
        *chart_blocks("rmse_skill", seasonal_rmse_charts),
        {"id": "thermo_heading", "type": "markdown",
         "body": "## Temperature, humidity, and pressure tell different stories\n\nThe native-unit graphics first compare absolute RMSE. For each quantity, one panel then separates total RMSE into persistent station bias and centered temporal error, while a second panel shows MAE. This avoids mixing RMSE and MAE on one crowded axis. Temperature is a broad degradation relative to REA-L-CH1. Pressure improves in RMSE mainly because persistent station bias is reduced, while centered temporal error is not. Relative humidity improves only in fall and that gain is likewise mainly bias-related."},
        {"id": "temperature_chart", "type": "chart", "chartId": "temperature_rmse"},
        {"id": "humidity_chart", "type": "chart", "chartId": "humidity_rmse"},
        {"id": "pressure_chart", "type": "chart", "chartId": "pressure_rmse"},
        *paired_chart_blocks(
            "thermo_anatomy", thermodynamic_rmse_charts,
            thermodynamic_mae_charts,
        ),
        {"id": "hydrology_heading", "type": "markdown", "sourceId": "national_file",
         "body": "## Precipitation worsens, while snow-height RMSE is mixed and event coverage is sparse\n\nHourly precipitation RMSE and correlation are worse than REA-L-CH1 in all four cases. Snow height is evaluated at 31 stations from the underlying evaluator output: HICAR has slightly lower equal-station RMSE in winter, spring, and fall and is effectively identical in summer. The snow sample is much smaller, summer snow has almost no temporal variance, and snow correlation is therefore not consistently defined; snow results should be treated as descriptive rather than a national added-value conclusion. Separate RMSE-anatomy and MAE panels keep all four events legible."},
        {"id": "precip_chart", "type": "chart", "chartId": "precipitation_rmse"},
        {"id": "snow_chart", "type": "chart", "chartId": "snow_rmse"},
        *paired_chart_blocks(
            "surface_anatomy", surface_rmse_charts, surface_mae_charts,
        ),
        finding("elevation_wind", "station_file"),
        {"id": "wind_speed_chart", "type": "chart", "chartId": "wind_speed_rmse"},
        {"id": "wind_vector_chart", "type": "chart", "chartId": "wind_vector_rmse"},
        {"id": "wind_direction_chart", "type": "chart", "chartId": "wind_direction_rmse"},
        {"id": "structure_heading", "type": "markdown",
         "body": "## Correlation and variability distinguish timing from amplitude\n\nRMSE alone does not show whether a model follows the observed sequence or reproduces its spread. Correlation measures temporal co-variation; the standard-deviation ratio measures amplitude, with 1 as the ideal. Each season is shown in its own panel so quantity labels remain readable. HICAR's main wind weakness is under-variability and negative speed bias rather than a repeated deterioration of the wind vector. Pressure's RMSE benefit is not accompanied by uniformly better centered variability."},
        *chart_blocks("correlation", correlation_charts),
        *chart_blocks("variability", variability_charts),
        finding("shortwave", "national_file"),
        {"id": "shortwave_rmse_chart", "type": "chart", "chartId": "shortwave_rmse"},
        {"id": "shortwave_scores_chart", "type": "chart", "chartId": "shortwave_scores"},
        {"id": "shortwave_structure_chart", "type": "chart", "chartId": "shortwave_structure"},
        {"id": "spatial_heading", "type": "markdown",
         "body": "## Terrain and local representativeness do not overturn the wind conclusion\n\nEach station is matched to the nearest admissible HICAR land grid cell. The season-specific terrain panels compare valleys (<−150 m), neutral terrain (±150 m), and ridges (>+150 m) relative to the surrounding 5 km terrain median, plus stations at or above 2000 m. Both scalar wind speed and the earth-relative wind vector are shown. The complete station-level and elevation-band evidence remains in the reproducible snapshot, while the report avoids densely labeled station-bin charts. Neighborhood means at 400 m and 1 km test whether a single 200 m cell is an unfair representation of a station."},
        *chart_blocks("terrain", terrain_charts),
        finding("footprint_sensitivity"),
        {"id": "footprint_chart", "type": "chart", "chartId": "footprint_wind"},
        finding("lead_time", "national_file"),
        *chart_blocks("restart_continuity", restart_charts),
        finding("restart", "restart_file"),
        {"id": "scope", "type": "markdown", "sourceId": "national_file",
         "body": f"## Scope, comparison basis, and score definitions\n\nThe four events contain {coverage['station_key_union_count']} distinct SwissMetNet station keys, but each quantity has its own availability and quality control. Graphics therefore expose the eligible station count in their tooltips. Seasonal RMSE is **sqrt(mean of station RMSE squared)**, so each station has equal weight. MAE is the mean absolute error. Bias is the signed mean model-minus-observation error. Centered RMSE removes each station's mean bias and measures time-varying error. Correlation measures co-variation; standard-deviation ratio compares modeled with observed temporal spread. Wind-direction scores use circular angular differences and require observed speed of at least 2.5 m s^-1."},
        {"id": "methods", "type": "markdown", "sourceId": "national_file",
         "body": f"## Validation and aggregation design\n\n**Station grain.** {method['station_grain']}.\n\n**Pairing.** {method['pairing_rule']}\n\n**Aggregation.** {method['aggregation']}\n\nHICAR 10-minute temperature, humidity, pressure, wind, and shortwave outputs are averaged to the six samples ending at each SwissMetNet hourly record. REA-L-CH1 uses adjacent hourly endpoints for temperature, humidity, pressure, and wind; precipitation is an ending-hour accumulation; snow height is an endpoint state. REA-L-CH1 direct and diffuse shortwave are archived as means accumulated since 00 UTC, so each ending-hour mean is recovered as h·A(h) − (h−1)·A(h−1), then the direct and diffuse components are summed. This implements the [fieldextra diagnostic definition of global shortwave](https://raw.githubusercontent.com/COSMO-ORG/fieldextra/refs/heads/develop/documentation/README.user) as downward direct plus diffuse surface shortwave while respecting the archived running-mean step type. HICAR grid-relative wind is rotated back to earth-relative east/north components before vector and direction scoring. The four events are independent weather episodes, not a climatology or a formal significance sample."},
        {"id": "limitations", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Limitations and uncertainty\n\n" + bullets(assessment["limitations"])},
        {"id": "next", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Recommended next steps\n\n" + bullets(assessment["recommended_next_steps"])},
        {"id": "questions", "type": "markdown", "sourceId": "assessment_file",
         "body": "## Further questions\n\n" + bullets(assessment["further_questions"])},
    ]
    manifest_sources = [
        {key: item[key] for key in ("id", "label", "path")} for item in sources
    ]
    return {
        "surface": "report",
        "manifest": {
            "version": 1,
            "surface": "report",
            "title": TITLE,
            "description": "Graphics-first meteorological quality assessment of 200 m HICAR downscaling against SwissMetNet and REA-L-CH1.",
            "generatedAt": evidence["generated_at"],
            "cards": cards,
            "charts": charts,
            "tables": tables,
            "sources": manifest_sources,
            "blocks": blocks,
        },
        "snapshot": {
            "version": 1,
            "generatedAt": evidence["generated_at"],
            "status": "ready",
            "datasets": datasets,
            "accessIssues": [],
        },
        "sources": sources,
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
        temporary = Path(stream.name)
    os.replace(temporary, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        artifact = build_artifact(load_evidence(args.inputs))
        write_json(args.output, artifact)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        parser.error(str(error))
    print(
        f"Wrote {args.output} with nine station quantities in a graphics-first assessment"
    )


if __name__ == "__main__":
    main()
