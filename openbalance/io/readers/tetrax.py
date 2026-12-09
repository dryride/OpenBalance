# -*- coding: utf-8 -*-
# Copyright 2026 O. Hofstätter (Mid Sweden University / FH Technikum Wien)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""
Reader für Tetrax Posturographie-System-Exporte (enthält M1 bis M8 in einer Datei).
"""

import os
import numpy as np
from openbalance.io.readers.base import BaseReader
from openbalance.core.trial import Trial
from openbalance import Session


class TetraxReader(BaseReader):
    """
    Liest einen Tetrax-Einzelexport (.txt), der alle Messungen (M1 bis M8,
    jeweils 4096 Zeilen = 4 Platten à 1024 Samples bei 32 Hz) enthält.
    """

    # Exakte Zeilenbereiche für M1 bis M8 aus der Tetrax-Exportdatei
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

    def _convert_data(self, data_lines):
        """Konvertiert String-Listen mit Komma-Dezimaltrennzeichen in ein NumPy-Array."""
        return np.asarray(
            [float(item.rstrip().replace(',', '.')) for item in data_lines],
            dtype=float
        )

    def _split_plates(self, block_1d: np.ndarray) -> np.ndarray:
        """
        Teilt den 4096-Sample-Stream in die 4 Platten auf:
        Tetrax-Stream A, B, C, D -> F1 (0:1024), F2 (1024:2048), F3 (3072:4096), F4 (2048:3072).
        """
        f1 = block_1d[0:1024]     # Platte A
        f2 = block_1d[1024:2048]  # Platte B
        f3 = block_1d[3072:4096]  # Platte D -> F3
        f4 = block_1d[2048:3072]  # Platte C -> F4
        return np.column_stack((f1, f2, f3, f4))

    def _extract_metadata(self, lines, filepath: str) -> dict:
        """Extrahiert die Patienten- und Messungs-Metadaten aus dem Tetrax-Header."""
        return {
            "name": lines[0].strip() if len(lines) > 0 else "",
            "surname": lines[6].strip() if len(lines) > 6 else "",
            "patient_id": lines[8].strip() if len(lines) > 8 else "",
            "dob": lines[9].strip() if len(lines) > 9 else "",
            "sex": lines[10].strip() if len(lines) > 10 else "",
            "date": lines[13].strip() if len(lines) > 13 else "",
            "file_info": os.path.basename(filepath),
        }

    def read_session(self, filepath: str, sample_rate: float = 32.0) -> Session:
        """
        Liest alle in der Tetrax-Datei vorhandenen Messungen (M1–M4 oder M1–M8)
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
        """Kompatibilitätsmethode für BaseReader: gibt ein einzelnes Trial (Standard: M1) zurück."""
        session = self.read_session(filepath, sample_rate=sample_rate)
        return session.trials[measurement_index]
