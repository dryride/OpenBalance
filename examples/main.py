# -*- coding: utf-8 -*-
# Copyright 2026 O. Hofstaetter (Mid Sweden University / FH Technikum Wien)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import sys
import csv
import argparse
import importlib
import numpy as np

from openbalance import Session
from openbalance.io.readers.open_balance import OpenBalanceReader
from openbalance.io.readers.amti_reader import AmtiCsvReader
from openbalance.io.readers.tetrax import TetraxReader
from openbalance.processing.filters import apply_lowpass_filter
from openbalance.visualization.plots import plot_cop_path
from openbalance.io.writers.pdf_report import generate_balance_report
from openbalance.processing.session_metrics import calculate_standard_romberg_set
from openbalance.processing.kinematics import (
    calculate_cop,
    calculate_tetrax_cop,
    aggregate_openbalance_quadrants,
    calculate_wdi,
    calculate_st,
    calculate_path_length,
    calculate_sway_areas,
    calculate_motion_derivatives
)


def read_metadata(filepath):
    """Liest die questions.txt ein (unterstützt Key:Value-Format sowie das zeilenweise GUI-Format)."""
    meta = {}
    if not os.path.exists(filepath):
        return meta

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f.readlines()]
    except UnicodeDecodeError:
        with open(filepath, 'r', encoding='cp1252') as f:
            lines = [line.strip() for line in f.readlines()]

    if any(':' in line for line in lines):
        for line in lines:
            if ':' in line:
                key, val = line.split(':', 1)
                meta[key.strip()] = val.strip()
    else:
        gui_keys = [
            "date", "surname", "name", "birth", "gender",
            "height", "weight", "pulse", "gforcer", "gforcel"
        ]
        for idx, key in enumerate(gui_keys):
            if idx < len(lines) and lines[idx]:
                meta[key] = lines[idx]

    return meta


def _parse_weight_kg(metadata: dict):
    """Extrahiert optional das Körpergewicht in kg aus den Patienten-Metadaten."""
    if not metadata:
        return None
    for key in ("weight", "Weight", "weight_kg", "Weight_kg"):
        val = metadata.get(key)
        if val is not None and str(val).strip() != "":
            try:
                w = float(str(val).replace(",", "."))
                if w > 0:
                    return w
            except ValueError:
                continue
    return None


def get_system_reader(system_name):
    """Lädt den passenden Reader aus der openbalance-Bibliothek."""
    system = system_name.lower()

    if system == "openbalance":
        return OpenBalanceReader()
    elif system == "amti":
        return AmtiCsvReader()
    elif system == "tetrax":
        return TetraxReader()
    elif system == "kistler":
        for mod_name, cls_name in [
            ("openbalance.io.readers.kistler_reader", "KistlerReader"),
            ("openbalance.io.readers.kistler", "KistlerReader"),
        ]:
            try:
                mod = importlib.import_module(mod_name)
                return getattr(mod, cls_name)()
            except (ImportError, AttributeError):
                continue
        raise RuntimeError(
            "KistlerReader konnte nicht gefunden werden. Bitte Modul-/Klassennamen in get_system_reader() anpassen."
        )

    raise ValueError(f"Unbekanntes Messsystem: {system_name}")


def apply_kinematics_to_trial(trial, system_name, weight_kg=None):
    """
    Wendet Tiefpassfilter sowie systemabhängige COP-, WDI-, ST-, Pfadlängen- und
    Sway-Area-Berechnungen auf ein bereits eingelesenes Trial-Objekt an.
    """
    system = system_name.lower()
    apply_lowpass_filter(trial, cutoff_freq=13.0)

    if system == "openbalance":
        # OpenBalance Sensor-Koordinaten (F1 bis F16)
        dx, dy = 4.0, 4.0
        """
        sensor_coords = [
            (-11.5 - dx, -7.0 - dy), (-11.5 + dx, -7.0 - dy), (-11.5 + dx, -7.0 + dy), (-11.5 + dx, 10.7 - dy),
            (-11.5 + dx, 10.7 + dy), (-11.5 - dx, 10.7 + dy), (-11.5 - dx, 10.7 - dy), (-11.5 - dx, -7.0 + dy),
            ( 11.5 - dx, -7.0 - dy), ( 11.5 + dx, -7.0 - dy), ( 11.5 + dx, -7.0 + dy), ( 11.5 + dx, 10.7 - dy),
            ( 11.5 + dx, 10.7 + dy), ( 11.5 - dx, 10.7 + dy), ( 11.5 - dx, 10.7 - dy), ( 11.5 - dx, -7.0 + dy)
        ]
        """
        # ADC left right error:
        sensor_coords = [
            ( 11.5 - dx, -7.0 - dy), ( 11.5 + dx, -7.0 - dy), ( 11.5 + dx, -7.0 + dy), ( 11.5 + dx, 10.7 - dy),
            ( 11.5 + dx, 10.7 + dy), ( 11.5 - dx, 10.7 + dy), ( 11.5 - dx, 10.7 - dy), ( 11.5 - dx, -7.0 + dy),
            (-11.5 - dx, -7.0 - dy), (-11.5 + dx, -7.0 - dy), (-11.5 + dx, -7.0 + dy), (-11.5 + dx, 10.7 - dy),
            (-11.5 + dx, 10.7 + dy), (-11.5 - dx, 10.7 + dy), (-11.5 - dx, 10.7 - dy), (-11.5 - dx, -7.0 + dy)
        ]
        calculate_cop(trial, sensor_coords)

        quads = aggregate_openbalance_quadrants(trial)
        calculate_wdi(trial, quads['LF'], quads['RF'], quads['LH'], quads['RH'])
        calculate_st(trial, quads['LF'], quads['RF'], quads['LH'], quads['RH'], weight_kg=weight_kg)

    elif system == "tetrax":
        # Spalten in trial.filtered_data: [F1 (LH), F2 (LF), F3 (RF), F4 (RH)] in Newton [N]
        fd = trial.filtered_data
        calculate_wdi(
            trial,
            force_lf=fd[:, 1],  # F2 (Vorfuß links)
            force_rf=fd[:, 2],  # F3 (Vorfuß rechts)
            force_lh=fd[:, 0],  # F1 (Ferse links)
            force_rh=fd[:, 3]   # F4 (Ferse rechts)
        )
        calculate_st(
            trial,
            force_lf=fd[:, 1],
            force_rf=fd[:, 2],
            force_lh=fd[:, 0],
            force_rh=fd[:, 3],
            weight_kg=weight_kg
        )
        calculate_tetrax_cop(trial)

    elif system == "amti":
        # Gefilterte COP-Kanäle (Spalten 6 & 7) in trial.parameters übernehmen
        if trial.filtered_data is not None and trial.filtered_data.shape[1] >= 8:
            trial.parameters['COP_x'] = trial.filtered_data[:, 6]
            trial.parameters['COP_y'] = trial.filtered_data[:, 7]

    elif system == "kistler":
        ch_names = getattr(trial, "channel_names", []) or []
        if trial.filtered_data is not None and "COP_x" in ch_names and "COP_y" in ch_names:
            trial.parameters["COP_x"] = trial.filtered_data[:, ch_names.index("COP_x")]
            trial.parameters["COP_y"] = trial.filtered_data[:, ch_names.index("COP_y")]

    else:
        # Fallback für zukünftige Systeme (z. B. Tymo):
        # Prüft, ob COP_x/COP_y über channel_names geliefert wurden, und übernimmt die gefilterten Spalten
        ch_names = getattr(trial, "channel_names", []) or []
        if trial.filtered_data is not None and "COP_x" in ch_names and "COP_y" in ch_names:
            trial.parameters["COP_x"] = trial.filtered_data[:, ch_names.index("COP_x")]
            trial.parameters["COP_y"] = trial.filtered_data[:, ch_names.index("COP_y")]
        elif "COP_x" not in getattr(trial, "parameters", {}) or "COP_y" not in trial.parameters:
            print(f"[WARNUNG] Keine COP-Zuordnung für System '{system_name}' definiert.")

    # Standardisierte Kinematik-Parameter für alle Systeme berechnen (sofern COP vorhanden)
    if 'COP_x' in getattr(trial, 'parameters', {}) and 'COP_y' in trial.parameters:
        calculate_path_length(trial)
        calculate_sway_areas(trial)
        calculate_motion_derivatives(trial)

    return trial


def load_trials_from_file(file_path, default_condition, system_name, reader, weight_kg=None):
    """
    Liest eine Datei ein und gibt IMMER eine Liste von fertig berechneten Trials zurück
    (bei Tetrax bis zu 8 Trials aus einer Datei, bei OpenBalance/AMTI/Kistler 1 Trial).
    """
    system = system_name.lower()

    if system == "tetrax":
        tetrax_session = reader.read_session(file_path)
        for trial in tetrax_session.trials:
            apply_kinematics_to_trial(trial, system_name, weight_kg=weight_kg)
        return tetrax_session.trials

    elif system == "openbalance":
        trial = reader.read(file_path, sample_rate=100)
        trial.condition = default_condition
        apply_kinematics_to_trial(trial, system_name, weight_kg=weight_kg)
        return [trial]

    elif system in ("amti", "kistler"):
        trial = reader.read(file_path)
        trial.condition = default_condition
        apply_kinematics_to_trial(trial, system_name, weight_kg=weight_kg)
        return [trial]

    raise ValueError(f"Unbekanntes Messsystem: {system_name}")


def create_session_plots_and_pdf(session, output_pdf_path, temp_plot_dir, lang="en"):
    """Erzeugt COP-Plots mit einheitlicher globaler Skalierung und generiert den PDF-Bericht."""
    os.makedirs(temp_plot_dir, exist_ok=True)
    all_cop_x, all_cop_y = [], []

    for t in session.trials:
        if 'COP_x' in t.parameters and 'COP_y' in t.parameters:
            all_cop_x.extend(t.parameters['COP_x'])
            all_cop_y.extend(t.parameters['COP_y'])

    if all_cop_x and all_cop_y:
        x_min, x_max = np.nanmin(all_cop_x), np.nanmax(all_cop_x)
        y_min, y_max = np.nanmin(all_cop_y), np.nanmax(all_cop_y)

        x_center = (x_max + x_min) / 2.0
        y_center = (y_max + y_min) / 2.0
        max_range = max(x_max - x_min, y_max - y_min) / 2.0
        padding = 1.0  # 1 cm Puffer

        global_limits = (
            x_center - max_range - padding,
            x_center + max_range + padding,
            y_center - max_range - padding,
            y_center + max_range + padding
        )
    else:
        global_limits = None

    for idx, trial in enumerate(session.trials):
        safe_cond = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(trial.condition))
        save_path = os.path.join(temp_plot_dir, f"plot_{idx}_{safe_cond}.png")
        plot_cop_path(trial, save_path, axis_limits=global_limits)
        trial.parameters['plot_path'] = save_path

    generate_balance_report(session, output_pdf_path, lang=lang)
    print(f"[OK] PDF-Bericht erstellt: {output_pdf_path}")


def extract_csv_rows(session, source_label, system_name, patient_meta):
    """Extrahiert alle skalaren Parameter (inkl. ST und Romberg) und Metadaten für den CSV-Export."""
    rows = []
    for trial in session.trials:
        combined_meta = {**patient_meta, **(getattr(trial, "metadata", {}) or {})}

        row = {
            "System": system_name,
            "Quelle": source_label,
            "Messung": trial.condition,
            **combined_meta
        }
        # Nur Einzelwerte übernehmen (keine COP-Arrays oder Hull/Ellipse-Objekte)
        for key, val in getattr(trial, "parameters", {}).items():
            if key == "plot_path":
                continue
            if isinstance(val, (int, float, str, bool, np.number)):
                row[key] = val
        rows.append(row)
    return rows


def export_to_csv(rows, csv_path):
    """Speichert alle gesammelten Auswertungszeilen in einer Semikolon-getrennten CSV-Datei."""
    if not rows:
        return

    fieldnames = list(dict.fromkeys(k for row in rows for k in row.keys()))
    with open(csv_path, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n[OK] Sammel-CSV gespeichert unter: {csv_path}")


def evaluate_folder(folder_path, system_name, reader, base_dir, create_pdf=True, lang="en"):
    """Wertet einen kompletten Messordner für ein beliebiges Messsystem aus."""
    print(f"\n--- Verarbeite Ordner ({system_name}): {folder_path} ---")
    questions_path = os.path.join(folder_path, "questions.txt")
    patient_meta = read_metadata(questions_path)
    weight_kg = _parse_weight_kg(patient_meta)
    session = Session(patient_metadata=patient_meta)

    candidate_files = [f"M{i}.txt" for i in range(1, 9)] + [f"U{i}.txt" for i in range(1, 21)]
    found_any = False

    # 1. Standard-Dateien (M1..M8 / U1..U20) prüfen
    for fname in candidate_files:
        fpath = os.path.join(folder_path, fname)
        if os.path.exists(fpath):
            found_any = True
            cond_name = os.path.splitext(fname)[0]
            print(f"  [OK] Lese {fname}...")
            try:
                trials = load_trials_from_file(fpath, cond_name, system_name, reader, weight_kg=weight_kg)
                for t in trials:
                    session.add_trial(t)
            except Exception as e:
                print(f"  [FEHLER] Konnte {fname} nicht verarbeiten: {e}")

    # 2. Fallback: Alle Datendateien im Ordner (z. B. Tetrax-, AMTI- oder Kistler-Ordner)
    if not found_any:
        for fname in sorted(os.listdir(folder_path)):
            if fname.lower() in ("questions.txt", "o1.txt", "o2.txt"):
                continue
            if fname.lower().endswith((".txt", ".csv", ".dat", ".tsv")):
                fpath = os.path.join(folder_path, fname)
                cond_name = os.path.splitext(fname)[0]
                print(f"  [OK] Lese {fname}...")
                try:
                    trials = load_trials_from_file(fpath, cond_name, system_name, reader, weight_kg=weight_kg)
                    for t in trials:
                        if system_name.lower() == "tetrax":
                            t.condition = f"{cond_name}_{t.condition}"
                        session.add_trial(t)
                except Exception as e:
                    print(f"  [FEHLER] Konnte {fname} nicht verarbeiten: {e}")

    if not session.trials:
        print(f"[WARNUNG] Keine auswertbaren Messungen in {folder_path} gefunden.")
        return []

    # Session-übergreifende Romberg-Quotienten berechnen (EC / EO)
    calculate_standard_romberg_set(session, parameters=("Path_Length", "Area_Ellipse", "ST"))

    folder_name = os.path.basename(os.path.normpath(folder_path))
    if create_pdf:
        temp_plot_dir = os.path.join(base_dir, "temp_plots", folder_name)
        output_pdf = os.path.join(folder_path, f"Ergebnisbericht_{folder_name}.pdf")
        create_session_plots_and_pdf(session, output_pdf, temp_plot_dir, lang=lang)

    return extract_csv_rows(session, folder_name, system_name, patient_meta)


def evaluate_standalone_files(file_paths, system_name, reader, base_dir, create_pdf=True, lang="en"):
    """Wertet direkt ausgewählte Einzeldateien (Tetrax, AMTI, Kistler, OpenBalance) aus."""
    print(f"\n--- Verarbeite {len(file_paths)} Einzeldatei(en) ({system_name}) ---")
    all_rows = []
    system = system_name.lower()

    # Sonderfall Tetrax: Jede Datei enthält bereits eine komplette Session (M1..M8)
    if system == "tetrax":
        for fpath in file_paths:
            fname_base = os.path.splitext(os.path.basename(fpath))[0]
            print(f"  [OK] Lese Tetrax-Session aus {os.path.basename(fpath)}...")
            try:
                tetrax_session = reader.read_session(fpath)
                for trial in tetrax_session.trials:
                    apply_kinematics_to_trial(trial, system_name)

                # Standard-Romberg-Quotienten für M1..M8 berechnen
                calculate_standard_romberg_set(
                    tetrax_session,
                    parameters=("Path_Length", "Area_Ellipse", "ST")
                )

                if create_pdf:
                    temp_plot_dir = os.path.join(base_dir, "temp_plots", f"tetrax_{fname_base}")
                    output_pdf = os.path.join(os.path.dirname(fpath), f"Ergebnisbericht_{fname_base}.pdf")
                    create_session_plots_and_pdf(tetrax_session, output_pdf, temp_plot_dir, lang=lang)

                all_rows.extend(
                    extract_csv_rows(tetrax_session, fname_base, system_name, tetrax_session.patient_metadata)
                )
            except Exception as e:
                print(f"  [FEHLER] Konnte Tetrax-Datei {fpath} nicht verarbeiten: {e}")
        return all_rows

    # Standardfall für AMTI, Kistler oder OpenBalance-Einzeldateien (1 Datei = 1 Trial)
    session = Session(patient_metadata={})
    for fpath in file_paths:
        parent_dir = os.path.dirname(fpath)
        questions_path = os.path.join(parent_dir, "questions.txt")
        patient_meta = read_metadata(questions_path)
        weight_kg = _parse_weight_kg(patient_meta)
        cond_name = os.path.splitext(os.path.basename(fpath))[0]
        source_label = os.path.basename(parent_dir) or cond_name

        print(f"  [OK] Lese {os.path.basename(fpath)}...")
        try:
            trials = load_trials_from_file(fpath, cond_name, system_name, reader, weight_kg=weight_kg)
            for t in trials:
                session.add_trial(t)
        except Exception as e:
            print(f"  [FEHLER] Konnte {fpath} nicht verarbeiten: {e}")

    if session.trials:
        calculate_standard_romberg_set(session, parameters=("Path_Length", "Area_Ellipse", "ST"))

        for t in session.trials:
            single_session = Session(patient_metadata=t.metadata or {})
            single_session.add_trial(t)
            all_rows.extend(extract_csv_rows(single_session, source_label, system_name, t.metadata or {}))

        if create_pdf:
            temp_plot_dir = os.path.join(base_dir, "temp_plots", f"batch_{system}")
            output_pdf = os.path.join(base_dir, f"Ergebnisbericht_{system_name}.pdf")
            create_session_plots_and_pdf(session, output_pdf, temp_plot_dir, lang=lang)

    return all_rows


if __name__ == "__main__":
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

    parser = argparse.ArgumentParser(description="OpenBalance Multi-System & Batch Auswertung")
    parser.add_argument("paths", nargs="*", help="Ein oder mehrere Messordner bzw. Messdateien")
    parser.add_argument(
        "--system",
        default="OpenBalance",
        choices=["OpenBalance", "Tetrax", "AMTI", "Kistler"],
        help="Verwendetes Messsystem (Standard: OpenBalance)"
    )
    parser.add_argument("--lang", default="en", choices=["en", "de"], help="Sprache für PDF-Berichte")
    parser.add_argument("--csv", action="store_true", help="Berechnete Parameter in einer CSV-Datei speichern")
    parser.add_argument("--no-pdf", action="store_true", help="PDF-Berichterstellung überspringen")
    args = parser.parse_args()

    target_paths = args.paths if args.paths else [
        os.path.join(BASE_DIR, "Messdaten", "Data_20260817-114544_Muster")
    ]

    print(f"=== Starte {args.system} Auswertung ===")
    reader = get_system_reader(args.system)
    create_pdf = not args.no_pdf

    folders = [p for p in target_paths if os.path.isdir(p)]
    files = [p for p in target_paths if os.path.isfile(p)]

    all_csv_rows = []

    for folder in folders:
        rows = evaluate_folder(folder, args.system, reader, BASE_DIR, create_pdf=create_pdf, lang=args.lang)
        all_csv_rows.extend(rows)

    if files:
        rows = evaluate_standalone_files(files, args.system, reader, BASE_DIR, create_pdf=create_pdf, lang=args.lang)
        all_csv_rows.extend(rows)

    is_batch = (len(folders) + (1 if files else 0)) > 1
    if all_csv_rows and (args.csv or is_batch):
        if len(folders) == 1 and not files:
            csv_output_path = os.path.join(folders[0], f"Ergebnisse_{args.system}.csv")
        else:
            csv_output_path = os.path.join(BASE_DIR, f"Batch_Auswertung_{args.system}.csv")
        export_to_csv(all_csv_rows, csv_output_path)

    print("\n=== Auswertung abgeschlossen ===")