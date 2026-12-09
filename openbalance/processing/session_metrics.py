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

"""
Session-level posturography metrics across multiple measurement conditions
(e.g., Romberg Quotient / Ratio comparing eyes-closed vs. eyes-open trials).
"""

import numpy as np


def calculate_romberg_quotient(
    session,
    cond_open: str = "M1",
    cond_closed: str = "M2",
    parameter: str = "Path_Length",
    ratio_name: str = None
) -> float:
    """
    Calculates the standard Romberg Quotient (RQ = Eyes Closed / Eyes Open)
    for a given kinematic parameter between two conditions within a session.

    References:
        - Njiokiktjien, C., & Van Parys, J. A. P. (1976). Romberg's sign expressed
          in a quotient. II. Pathology. Agressologie, 17(Spec No D), 19-24.
        - Prieto, T. E., Myklebust, J. B., Hoffmann, R. G., Lovett, E. G., &
          Myklebust, B. M. (1996). Measures of postural steadiness: differences
          between healthy and elderly adults. IEEE Transactions on Biomedical
          Engineering, 43(9), 956-966.

    :param session: The Session object containing processed Trial objects.
    :param cond_open: Condition label for the eyes-open trial (default: 'M1').
    :param cond_closed: Condition label for the eyes-closed trial (default: 'M2').
    :param parameter: Key in trial.parameters to compare (e.g., 'Path_Length',
                      'Area_Ellipse', 'Area_Hull', 'ST').
    :param ratio_name: Optional custom key for storing the result. Defaults to
                       'Romberg_<parameter>_<cond_closed>_<cond_open>'.
    :return: Computed Romberg Quotient (EC / EO) as float, or np.nan if unavailable.
    """
    trials_by_cond = {
        str(t.condition): t for t in getattr(session, "trials", [])
    }

    if cond_open not in trials_by_cond or cond_closed not in trials_by_cond:
        return np.nan

    t_open = trials_by_cond[cond_open]
    t_closed = trials_by_cond[cond_closed]

    val_open = t_open.parameters.get(parameter, np.nan)
    val_closed = t_closed.parameters.get(parameter, np.nan)

    if np.isnan(val_open) or np.isnan(val_closed) or val_open == 0:
        ratio = np.nan
    else:
        ratio = float(val_closed / val_open)

    if not ratio_name:
        ratio_name = f"Romberg_{parameter}_{cond_closed}_{cond_open}"

    # Store at session level for report generation
    if not hasattr(session, "metrics"):
        session.metrics = {}
    session.metrics[ratio_name] = ratio

    # Store in the eyes-closed trial so tabular CSV exports include it automatically
    t_closed.parameters[ratio_name] = ratio

    return ratio


def calculate_standard_romberg_set(
    session,
    parameters=("Path_Length", "Area_Ellipse", "ST")
) -> dict:
    """
    Computes the standard Romberg Quotients (EC / EO) for all canonical
    4DBS / Tetrax condition pairs present in the session:
        - sROI1: M2 / M1 (eyes closed vs. eyes open, solid ground)
        - sROI2: M4 / M3 (eyes closed vs. eyes open, foam pads)
        - dROI1: M6 / M5 (eyes closed vs. eyes open, dynamic / unstable)
        - dROI2: M8 / M7 (eyes closed vs. eyes open, dynamic / unstable + foam pads)

    :param session: The Session object containing processed Trial objects.
    :param parameters: Tuple or list of parameter keys to evaluate.
    :return: Dictionary mapping metric names to their computed quotient values.
    """
    condition_pairs = [
        ("M1", "M2", "sROI1"),
        ("M3", "M4", "sROI2"),
        ("M5", "M6", "dROI1"),
        ("M7", "M8", "dROI2"),
    ]

    results = {}
    for cond_eo, cond_ec, prefix in condition_pairs:
        for param in parameters:
            metric_name = f"{prefix}_{param}"
            val = calculate_romberg_quotient(
                session=session,
                cond_open=cond_eo,
                cond_closed=cond_ec,
                parameter=param,
                ratio_name=metric_name
            )
            if not np.isnan(val):
                results[metric_name] = val

    return results
