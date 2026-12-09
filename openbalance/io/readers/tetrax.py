# -*- coding: utf-8 -*-
# Copyright 2026 O. Hofstätter (Mid Sweden University / FH Technikum Wien)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""
Reader für Tetrax Posturographie-System-Exporte (enthält M1 bis M4 oder M1 bis M8 in einer Datei).
Konvertiert die vier Messplatten (A, B, C, D) in die OpenBalance-Reihenfolge [F1, F2, F3, F4]
und rechnet die Kräfte einheitlich in Newton [N] um.
"""

import os
import datetime
import numpy as np
from scipy.constants import g as GRAVITY

from openbalance.io.readers.base import BaseReader
from openbalance.core.trial import Trial
from openbalance import Session


class TetraxReader(BaseReader):
    """
    Liest einen Tetrax-Einzelexport (.txt) ein.
    Jede Messung (M1..M8) besteht aus 4096 Samples (4 Platten à 1024 Samples bei 32 Hz).
    """

    # Exakte Zeilenbereiche der Messblöcke M1 bis M8 in der Tetrax-Exportdatei
    MEASUREMENT_RANGES = [
        ("M1", 28, 4124),
        ("M2", 4125, 8221),
        ("M3", 8222, 12318),
        ("M4", 12319, 16415),
        ("M5", 16416, 20512),
        ("M6", 20513, 24609),
        ("M7", 24610, 28706),
        ("M8", 28707, 32803),
    ]

    def _convert_data(self, data_lines) -> np.ndarray:
        """
        Konvertiert String-Listen mit Komma-Dezimaltrennzeichen (kg)
        in ein NumPy-Array in Newton [N].
        """
        values_kg = np.asarray(
            [float(item.rstrip().replace(',', '.')) for item in data_lines],
            dtype=float
        )
        return values_kg * GRAVITY

    def _split_plates(self, block_1d: np.ndarray) -> np.ndarray:
        """
        Teilt den 4096-Sample-Stream in die 4 Platten auf (im Uhrzeigersinn ab Ferse links):
        Tetrax-Stream A, B, C, D -> F1 (0:1024), F2 (1024:2048), F3 (3072:4096), F4 (2048:3072).
        """
        f1 = block_1d[0:1024]     # Platte A: Ferse links (LH)
        f2 = block_1d[1024:2048]  # Platte B: Vorfuß links (LF)
        f3 = block_1d[3072:4096]  # Platte D: Vorfuß rechts (RF)
        f4 = block_1d[2048:3072]  # Platte C: Ferse rechts (RH)
        return np.column_stack((f1, f2, f3, f4))

    def _calculate_age(self, dob_str: str, meas_date_str: str) -> str:
        """Berechnet das Alter zum Messzeitpunkt aus Geburts- und Messdatum."""
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                dob = datetime.datetime.strptime(dob_str.strip(), fmt)
                mdate = datetime.datetime.strptime(meas_date_str.strip().split()[0], fmt)
                age = mdate.year - dob.year - ((mdate.month, mdate.day) < (dob.month, dob.day))
                return str(age)
            except ValueError:
                continue
        return ""

    def _extract_metadata(self, lines, filepath: str) -> dict:
        """Extrahiert Patienten- und Sitzungsmetadaten aus dem Tetrax-Dateiheader."""
        meas_date = lines[13].strip() if len(lines) > 13 else ""
        dob = lines[9].strip() if len(lines) > 9 else ""
        name = lines[0].strip() if len(lines) > 0 else ""
        if not name and len(lines) > 7:
            name = lines[7].strip()

        return {
            "name": name,
            "surname": lines[6].strip() if len(lines) > 6 else "",
            "patient_id": lines[8].strip() if len(lines) > 8 else "",
            "dob": dob,
            "age": self._calculate_age(dob, meas_date),
            "sex": lines[10].strip() if len(lines) > 10 else "",
            "date": meas_date,
            "file_info": os.path.basename(filepath),
        }

    def read_session(self, filepath: str, sample_rate: float = 32.0) -> Session:
        """
        Liest alle in der Tetrax-Exportdatei enthaltenen Messungen (M1–M4 oder M1–M8)
        als vollständige Session mit einzelnen Trial-Objekten ein.
        """
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as file_obj:
            lines = file_obj.readlines()

        metadata = self._extract_metadata(lines, filepath)
        session = Session(patient_metadata=metadata)

        for cond_name, start_idx, end_idx in self.MEASUREMENT_RANGES:
            # Unterstützt sowohl 4-Messungs- als auch 8-Messungs-Exporte
            if len(lines) < end_idx:
                break

            block_1d = self._convert_data(lines[start_idx:end_idx])
            if len(block_1d) < 4096:
                break

            raw_data = self._split_plates(block_1d)
            trial = Trial(
                raw_data=raw_data,
                sample_rate=sample_rate,
                channel_names=["F1", "F2", "F3", "F4"],
                metadata=metadata
            )
            trial.condition = cond_name
            trial.duration = len(raw_data) / sample_rate
            session.add_trial(trial)

        if not session.trials:
            raise ValueError(f"Keine gültigen Tetrax-Messblöcke in {filepath} gefunden.")

        return session

    def read(self, filepath: str, sample_rate: float = 32.0, measurement_index: int = 0) -> Trial:
        """
        Kompatibilitätsmethode für BaseReader: gibt ein einzelnes Trial (Standard: M1) zurück.
        """
        session = self.read_session(filepath, sample_rate=sample_rate)
        if measurement_index >= len(session.trials):
            raise IndexError(
                f"Messungsindex {measurement_index} nicht vorhanden "
                f"(Datei enthält {len(session.trials)} Messungen)."
            )
        return session.trials[measurement_index]
