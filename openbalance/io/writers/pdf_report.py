# Copyright 2026 O. Hofstaetter (Mid Sweden University / FH Technikum Wien)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

from fpdf import FPDF
import datetime
from openbalance.io.writers.languages import TRANSLATIONS


class BalancePDF(FPDF):
    def __init__(self, lang="en"):
        super().__init__()
        self.lang = lang
        self.t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])

    def header(self):
        """Zeichnet den Berichtskopf mit dem übersetzten Titel."""
        self.set_font('Arial', 'B', 15)
        self.cell(0, 10, self.t["report_title"], 0, 1, 'C')
        self.set_font('Arial', 'I', 8)
        self.cell(0, 5, self.t["header_confidential"], 0, 1, 'C')
        self.ln(10)

    def footer(self):
        """Zeichnet die Fußzeile mit der Seitenzahl."""
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'{self.t["footer_page"]} {self.page_no()}', 0, 0, 'C')


def generate_balance_report(session, output_filename, lang="en"):
    t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])

    pdf = BalancePDF(lang=lang)
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # 1. Patienten-Metadaten (linke Spalte oben)
    top_y = pdf.get_y()
    pdf.set_font('Arial', 'B', 12)
    pdf.cell(90, 8, t["patient_data"], 0, 1)

    pdf.set_font('Arial', '', 10)
    meta = session.patient_metadata
    # Unterstützt sowohl Groß- als auch Kleinschreibung in den Metadaten
    p_name = meta.get('Name') or f"{meta.get('surname', '')} {meta.get('name', '')}".strip() or 'N/A'
    p_age = meta.get('Age') or meta.get('age', 'N/A')

    pdf.cell(90, 6, f"{t['name']}: {p_name}", 0, 1)
    pdf.cell(90, 6, f"{t['age']}: {p_age}", 0, 1)
    pdf.cell(90, 6, f"{t['date']}: {datetime.date.today().strftime('%d.%m.%Y')}", 0, 1)

    # 1b. Romberg-Quotienten-Box (rechte Spalte oben, falls vorhanden)
    metrics = getattr(session, "metrics", {}) or {}
    romberg_pairs = [
        ("sROI1 (M2/M1)", "sROI1_Path_Length", "sROI1_Area_Ellipse", "sROI1_ST"),
        ("sROI2 (M4/M3)", "sROI2_Path_Length", "sROI2_Area_Ellipse", "sROI2_ST"),
        ("dROI1 (M6/M5)", "dROI1_Path_Length", "dROI1_Area_Ellipse", "dROI1_ST"),
        ("dROI2 (M8/M7)", "dROI2_Path_Length", "dROI2_Area_Ellipse", "dROI2_ST"),
    ]

    available_rows = [
        (label, metrics.get(k_pl), metrics.get(k_area), metrics.get(k_st))
        for label, k_pl, k_area, k_st in romberg_pairs
        if any(k in metrics for k in (k_pl, k_area, k_st))
    ]

    if available_rows:
        box_x = 110
        pdf.set_xy(box_x, top_y)
        pdf.set_font('Arial', 'B', 10)
        pdf.cell(85, 7, t.get("romberg_title", "Romberg Quotients (EC / EO)"), 0, 1)

        # Tabellenkopf
        pdf.set_x(box_x)
        pdf.set_font('Arial', 'B', 7.5)
        pdf.cell(28, 4.5, "Condition", border="B")
        pdf.cell(19, 4.5, f"{t['pl_short']}", border="B", align="R")
        pdf.cell(19, 4.5, f"{t['pea_short']}", border="B", align="R")
        pdf.cell(19, 4.5, f"{t.get('st_short', 'ST')}", border="B", align="R", ln=1)

        # Tabellenzeilen
        pdf.set_font('Arial', '', 7.5)
        for label, v_pl, v_area, v_st in available_rows:
            pdf.set_x(box_x)
            pdf.cell(28, 4.5, label)
            pdf.cell(19, 4.5, f"{v_pl:.2f}" if v_pl is not None else "-", align="R")
            pdf.cell(19, 4.5, f"{v_area:.2f}" if v_area is not None else "-", align="R")
            pdf.cell(19, 4.5, f"{v_st:.2f}" if v_st is not None else "-", align="R", ln=1)

    # Genug Abstand unter beiden oberen Blöcken sicherstellen
    pdf.set_y(max(pdf.get_y(), top_y + 28) + 6)

    # 2. Bilder mit übersetzten Werten (2x2 Raster pro Seite)
    y_start = pdf.get_y()
    x_positions = [15, 110]

    for idx, trial in enumerate(session.trials):
        idx_on_page = idx % 4
        col = idx_on_page % 2
        row = idx_on_page // 2

        if idx > 0 and idx_on_page == 0:
            pdf.add_page()
            y_start = 30

        x = x_positions[col]
        y = y_start + (row * 96)

        # Titel der Messung + optionaler Romberg-Hinweis bei EC-Messungen (M2, M4, M6, M8)
        rq_pl = next(
            (val for key, val in trial.parameters.items() if key.endswith("_Path_Length") and "ROI" in key),
            None
        )
        header_text = f"{t['measurement']} {trial.condition}"
        if rq_pl is not None:
            header_text += f"  ({t.get('rq_short', 'RQ')}: {rq_pl:.2f})"

        pdf.set_font('Arial', 'B', 10)
        pdf.text(x, y, header_text)

        if 'plot_path' in trial.parameters:
            pdf.image(trial.parameters['plot_path'], x=x, y=y + 1, w=70)

        # Parameter aus dem Trial abholen
        path_len = trial.parameters.get('Path_Length', 0.0)
        wdi = trial.parameters.get('WDI', 0.0)
        st_val = trial.parameters.get('ST', 0.0)
        a_hull = trial.parameters.get('Area_Hull', 0.0)
        a_ell = trial.parameters.get('Area_Ellipse', 0.0)
        a_circ = trial.parameters.get('Area_Circle', 0.0)
        a_diff = trial.parameters.get('Area_Diff', 0.0)
        a_ratio = trial.parameters.get('Area_Ratio', 0.0)

        # Bewegungsableitungen (v, a, j) abholen
        vx_mean = trial.parameters.get('COP_x_velocity_mean', 0.0)
        vy_mean = trial.parameters.get('COP_y_velocity_mean', 0.0)
        ax_mean = trial.parameters.get('COP_x_acceleration_mean', 0.0)
        ay_mean = trial.parameters.get('COP_y_acceleration_mean', 0.0)
        jx_mean = trial.parameters.get('COP_x_jerk_mean', 0.0)
        jy_mean = trial.parameters.get('COP_y_jerk_mean', 0.0)

        # --- ZWEISPALTIGES PARAMETER-LAYOUT ---
        pdf.set_font('Arial', '', 7)
        text_y = y + 74
        line_h = 3.5
        col2_offset = 38
        col2_x = x + col2_offset

        # SPALTE 1: Basis-Werte & Outlier-Parameter
        pdf.text(x, text_y, f"{t['pl_short']}: {path_len:.2f} {t['unit_cm']}")
        pdf.text(x, text_y + line_h, f"{t['wdi_short']}: {wdi:.2f} %")

        pdf.set_font('Arial', 'B', 7)
        pdf.text(x, text_y + 2 * line_h, f"{t['oea_short']}: {a_diff:.2f} {t['unit_cm2']}")
        pdf.text(x, text_y + 3 * line_h, f"{t['oer_short']}: {a_ratio:.2f}")

        # SPALTE 2: Flächen-Vergleich & ST
        pdf.set_font('Arial', 'I', 7)
        pdf.text(col2_x, text_y, f"{t['cha_short']}: {a_hull:.2f} {t['unit_cm2']}")
        pdf.text(col2_x, text_y + line_h, f"{t['pea_short']}: {a_ell:.2f} {t['unit_cm2']}")
        pdf.text(col2_x, text_y + 2 * line_h, f"{t['cca_short']}: {a_circ:.2f} {t['unit_cm2']}")
        pdf.text(col2_x, text_y + 3 * line_h, f"{t.get('st_short', 'ST')}: {st_val:.2f}")

        # --- BEWEGUNGSAUSWERTUNG: v, a, j (X / Y Mittelwerte) ---
        pdf.set_font('Arial', '', 6.5)
        deriv_y = text_y + 4.3 * line_h
        u_cms = t.get('unit_cms', 'cm/s')
        u_cms2 = t.get('unit_cms2', 'cm/s²')
        u_cms3 = t.get('unit_cms3', 'cm/s³')

        pdf.text(x, deriv_y, f"v (x/y): {vx_mean:.2f} / {vy_mean:.2f} {u_cms}")
        pdf.text(col2_x, deriv_y, f"a (x/y): {ax_mean:.1f} / {ay_mean:.1f} {u_cms2}")
        pdf.text(x, deriv_y + line_h, f"j (x/y): {jx_mean:.0f} / {jy_mean:.0f} {u_cms3}")

    pdf.output(output_filename)