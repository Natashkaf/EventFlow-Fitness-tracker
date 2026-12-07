# -*- coding: utf-8 -*-
"""Решения ТФКП в стиле практики (тетрадь)."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = Path(__file__).resolve().parent
OUT_FILE = OUT / "Resheniya_TFKP.docx"


def font(run, size=12, bold=False, italic=False):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic


def title(doc, text, size=16):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    font(r, size=size, bold=True)


def task(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    font(r, size=13, bold=True)
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)


def para(doc, text, indent=True, bold=False, after=3):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(after)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.75)
    r = p.add_run(text)
    font(r, bold=bold)
    return p


def form(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    font(r, italic=True)


def ans(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("Ответ: ")
    font(r, bold=True)
    r2 = p.add_run(text)
    font(r2)


def pic(doc, name, width=Cm(12)):
    path = OUT / name
    if path.exists():
        doc.add_picture(str(path), width=width)
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2)
    sec.bottom_margin = Cm(2)
    sec.left_margin = Cm(2.5)
    sec.right_margin = Cm(1.5)
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    title(doc, "Практика. ТФКП")
    title(doc, "Решения задач 1–15", size=14)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Оформление в стиле тетрадных решений")
    font(r, size=11, italic=True)

    # ===== 1 =====
    task(doc, "Задача 1. Найти все значения корня ∛8.")
    para(doc, "Запишем число в тригонометрической форме:")
    form(doc, "8 = 8 (cos 0 + i sin 0) = 8 (cos(2πk) + i sin(2πk)),  k ∈ ℤ.")
    para(doc, "По формуле корня (Муавра):")
    form(doc, "∛z = ∛r ( cos((φ + 2πk)/n) + i sin((φ + 2πk)/n) ),  k = 0,…,n−1.")
    form(doc, "∛8 = 2 ( cos(2πk/3) + i sin(2πk/3) ),  k = 0, 1, 2.")
    para(doc, "k = 0:")
    form(doc, "w₀ = 2 (cos 0 + i sin 0) = 2.")
    para(doc, "k = 1:")
    form(doc, "w₁ = 2 (cos(2π/3) + i sin(2π/3)) = 2(−1/2 + i √3/2) = −1 + i√3.")
    para(doc, "k = 2:")
    form(doc, "w₂ = 2 (cos(4π/3) + i sin(4π/3)) = 2(−1/2 − i √3/2) = −1 − i√3.")
    pic(doc, "roots_task1.png", Cm(9))
    ans(doc, "2;  −1 + i√3;  −1 − i√3.")

    # ===== 2 =====
    task(doc, "Задача 2. Представить в алгебраической форме ch(1 − πi).")
    para(doc, "Формула:")
    form(doc, "ch(x + iy) = ch x · cos y − i · sh x · sin y.")
    para(doc, "Здесь x = 1, y = −π:")
    form(doc, "cos(−π) = −1,   sin(−π) = 0.")
    form(doc, "ch(1 − πi) = ch 1 · (−1) − i · sh 1 · 0 = − ch 1.")
    para(doc, "Проверка через определение ch z = (e^z + e^{−z})/2:")
    form(doc, "e^{1−πi} = e · e^{−πi} = −e,   e^{−1+πi} = e^{−1} · (−1) = −1/e,")
    form(doc, "ch(1 − πi) = (−e − 1/e)/2 = − ch 1.")
    ans(doc, "−ch 1  (действительное число).")

    # ===== 3 =====
    task(doc, "Задача 3. Представить в алгебраической форме Arcch(3i).")
    para(doc, "По определению (многозначная функция):")
    form(doc, "Arcch w = Ln( w + √(w² − 1) ).")
    form(doc, "w = 3i  ⇒  w² − 1 = −9 − 1 = −10  ⇒  √(−10) = ± i√10.")
    para(doc, "Первая ветвь корня: √ = i√10.")
    form(doc, "3i + i√10 = i(3 + √10).")
    form(doc, "|i(3+√10)| = 3+√10,   Arg = π/2 + 2πk.")
    form(doc, "Ln = ln(3+√10) + i(π/2 + 2πk),  k ∈ ℤ.")
    para(doc, "Вторая ветвь корня: √ = −i√10.")
    form(doc, "3i − i√10 = i(3 − √10) = −i(√10 − 3)")
    form(doc, "(так как 3 − √10 < 0).")
    form(doc, "|…| = √10 − 3,   Arg = −π/2 + 2πk.")
    para(doc, "Заметим: (3+√10)(√10−3) = 1 ⇒ ln(√10−3) = −ln(3+√10).")
    form(doc, "Ln = −ln(3+√10) + i(−π/2 + 2πk),  k ∈ ℤ.")
    para(doc, "Проверка: ch(α + iπ/2) = i sh α; при α = Arsh 3 = ln(3+√10) получаем 3i.")
    ans(
        doc,
        "ln(3+√10) + i(π/2+2πk)  и  −ln(3+√10) + i(−π/2+2πk),  k ∈ ℤ.",
    )

    # ===== 4 =====
    task(doc, "Задача 4. Представить в алгебраической форме (−i)^{2i}.")
    para(doc, "По определению a^b = exp(b · Log a), где Log — многозначный логарифм.")
    form(doc, "−i = e^{i(−π/2 + 2πk)},  k ∈ ℤ,")
    form(doc, "Log(−i) = ln|−i| + i(−π/2 + 2πk) = i(−π/2 + 2πk).")
    form(doc, "2i · Log(−i) = 2i · i(−π/2 + 2πk) = −2(−π/2 + 2πk) = π − 4πk.")
    form(doc, "(−i)^{2i} = e^{π − 4πk} = e^{π(1 − 4k)},  k ∈ ℤ.")
    ans(doc, "e^{π(1−4k)},  k ∈ ℤ.")

    # ===== 5 =====
    task(doc, "Задача 5. Представить в алгебраической форме Ln(e²).")
    para(doc, "Как в тетради: Ln z = ln|z| + i Arg z,  Arg z = arg z + 2πk.")
    form(doc, "e² = e² · (cos(2πk) + i sin(2πk)),  |e²| = e²,  Arg = 2πk.")
    form(doc, "Ln(e²) = ln(e²) + i · 2πk = 2 + 2πik,  k ∈ ℤ.")
    para(doc, "Главное значение: ln(e²) = 2.")
    ans(doc, "2 + 2πik,  k ∈ ℤ.")

    # ===== 6 =====
    task(doc, "Задача 6. Вычертить область, заданную неравенствами.")
    form(doc, "|z − 1| > 1,   −1 < Im z < 0,   0 ≤ Re z < 3.")
    para(doc, "1) |z − 1| > 1 — внешность круга с центром 1 и радиусом 1 (окружность не входит).")
    para(doc, "2) −1 < Im z < 0 — открытая горизонтальная полоса.")
    para(doc, "3) 0 ≤ Re z < 3 — полуоткрытая вертикальная полоса (x = 0 входит, x = 3 — нет).")
    para(
        doc,
        "Область D — пересечение: часть полосы 0 ≤ x < 3, −1 < y < 0 вне круга "
        "(x−1)² + y² ≤ 1. Окружность касается y = −1 в точке (1, −1).",
    )
    pic(doc, "region_task6.png", Cm(13))
    ans(doc, "см. чертёж (закрашенная область D).")

    # ===== 7 =====
    task(doc, "Задача 7. Определить вид пути z = 2e^{2it} − 1/e^{2it}.")
    para(doc, "Раскроем по Эйлеру (как в практике для эллипса/гиперболы):")
    form(doc, "e^{2it} = cos 2t + i sin 2t,   e^{−2it} = cos 2t − i sin 2t.")
    form(doc, "z = 2(cos 2t + i sin 2t) − (cos 2t − i sin 2t)")
    form(doc, "  = (2 cos 2t − cos 2t) + i(2 sin 2t + sin 2t)")
    form(doc, "  = cos 2t + 3i sin 2t.")
    para(doc, "Значит:")
    form(doc, "{ x = cos 2t")
    form(doc, "{ y = 3 sin 2t")
    para(doc, "Исключаем параметр: x² + y²/9 = cos² 2t + sin² 2t = 1.")
    form(doc, "x² + y²/9 = 1  — эллипс.")
    para(
        doc,
        "Путь замкнут (период по t равен π). |z| ≤ 3 — путь ограничен, "
        "через точку ∞ не проходит.",
    )
    pic(doc, "ellipse_task7.png", Cm(10))
    ans(doc, "эллипс x² + y²/9 = 1; через ∞ не проходит.")

    # ===== 8 =====
    task(doc, "Задача 8. Восстановить f(z) по v = 2xy − 2y, f(0) = 1.")
    form(doc, "v = 2y(x − 1).")
    para(doc, "Условия Коши–Римана: u_x = v_y,  u_y = −v_x.")
    form(doc, "v_y = 2x − 2,   v_x = 2y.")
    form(doc, "u_x = 2x − 2  ⇒  u = x² − 2x + g(y).")
    form(doc, "u_y = g'(y) = −2y  ⇒  g(y) = −y² + C.")
    form(doc, "u = x² − 2x − y² + C.")
    form(doc, "f = u + iv = (x² − y² + 2ixy) − 2(x + iy) + C = z² − 2z + C.")
    form(doc, "f(0) = 1  ⇒  C = 1  ⇒  f(z) = z² − 2z + 1 = (z − 1)².")
    ans(doc, "f(z) = (z − 1)².")

    # ===== 9 =====
    task(doc, "Задача 9. ∫_L |z| z dz,  L = {|z| = 4, Re z ≥ 0}.")
    para(doc, "L — правая полуокружность радиуса 4. Параметризация (как в практике):")
    form(doc, "z = 4 e^{it},   t ∈ [−π/2, π/2],   dz = 4i e^{it} dt,   |z| = 4.")
    form(doc, "|z| z dz = 4 · 4e^{it} · 4i e^{it} dt = 64i e^{2it} dt.")
    form(doc, "∫ = ∫_{−π/2}^{π/2} 64i e^{2it} dt = 32 e^{2it} |_{−π/2}^{π/2}")
    form(doc, "  = 32 (e^{iπ} − e^{−iπ}) = 32(−1 − (−1)) = 0.")
    ans(doc, "0.")

    # ===== 10 =====
    task(
        doc,
        "Задача 10. Радиус сходимости Σ (1 + i^n)(2^{n²} + i) z^{n²}.",
    )
    para(
        doc,
        "Ряд лакунарный: ненулевые коэффициенты только при степенях n². "
        "Как в похожем примере с z^{n²}, используем формулу Коши–Адамара:",
    )
    form(doc, "1/R = limsup_{m→∞} |a_m|^{1/m}.")
    para(doc, "При m = n² (и 1 + i^n ≠ 0, т.е. n ≢ 2 (mod 4)):")
    form(doc, "|a_{n²}|^{1/n²} = |1 + i^n|^{1/n²} · |2^{n²} + i|^{1/n²}.")
    para(doc, "Значения 1 + i^n: при i^n = 1, i, −i получаем 2, 1+i, 1−i (модули ≤ √5, ≥ 1).")
    form(doc, "1 ≤ |1 + i^n| ≤ √5  ⇒  |1 + i^n|^{1/n²} → 1.")
    form(doc, "|2^{n²} + i|^{1/n²} = 2 · |1 + i 2^{−n²}|^{1/n²} → 2.")
    form(doc, "Значит limsup = 2  ⇒  R = 1/2.")
    ans(doc, "R = 1/2.")

    # ===== 11 =====
    task(doc, "Задача 11. Лорановские разложения f(z) = (z+2)/(z + z² − 2z³) в 0 и в ∞.")
    para(doc, "Разложим знаменатель (как в практике с простейшими дробями):")
    form(doc, "z + z² − 2z³ = z(1 + z − 2z²) = z(1 + 2z)(1 − z).")
    form(doc, "f(z) = (z+2) / [z(1+2z)(1−z)].")
    para(doc, "Полюсы: z = 0, z = −1/2, z = 1.")
    form(doc, "f = A/z + B/(1+2z) + C/(1−z).")
    para(doc, "z = 0: A · 1 · 1 = 2 ⇒ A = 2.")
    para(doc, "z = 1: C · 1 · 3 = 3 ⇒ C = 1.")
    para(doc, "z = −1/2: B(−1/2)(3/2) = 3/2 ⇒ −3B/4 = 3/2 ⇒ B = −2.")
    form(doc, "f(z) = 2/z − 2/(1+2z) + 1/(1−z).")

    para(doc, "Разложение в 0 (кольцо 0 < |z| < 1/2):", bold=True)
    form(doc, "1/(1+2z) = Σ_{n=0}^∞ (−1)^n (2z)^n = Σ (−1)^n 2^n z^n,  |z| < 1/2,")
    form(doc, "1/(1−z) = Σ_{n=0}^∞ z^n,  |z| < 1.")
    form(doc, "f(z) = 2/z + Σ_{n=0}^∞ [1 − (−1)^n 2^{n+1}] z^n,   0 < |z| < 1/2.")

    para(doc, "Разложение в ∞ (|z| > 1):", bold=True)
    form(doc, "1/(1−z) = −1/z · 1/(1 − 1/z) = −Σ_{n=1}^∞ z^{−n},  |z| > 1,")
    form(doc, "−2/(1+2z) = −1/z · 1/(1 + 1/(2z)) = −Σ_{n=0}^∞ (−1)^n 2^{−n} z^{−n−1},  |z| > 1/2.")
    form(doc, "f(z) = 2z^{−1} − Σ_{n=0}^∞ (−1)^n 2^{−n} z^{−n−1} − Σ_{n=1}^∞ z^{−n},  |z| > 1.")
    para(doc, "Коэффициент при z^{−1}: 2 − 1 − 1 = 0. Для m ≥ 2:")
    form(doc, "f(z) = − Σ_{m=2}^∞ [1 + (−1)^{m−1} 2^{1−m}] z^{−m},   |z| > 1.")
    ans(doc, "см. разложения выше (в 0 и в ∞).")

    # ===== 12 =====
    task(
        doc,
        "Задача 12. Все лорановские разложения (z−2)/((z+1)(z−3)) по степеням z−z₀, "
        "z₀ = 3+i.",
    )
    para(doc, "Простейшие дроби (как в практике 25.11):")
    form(doc, "(z−2)/((z+1)(z−3)) = 3/(4(z+1)) + 1/(4(z−3)).")
    form(doc, "w = z − z₀ = z − (3+i)  ⇒  z = w + 3 + i.")
    form(doc, "z+1 = w+4+i,   z−3 = w+i.")
    form(doc, "f = 3/(4(w+4+i)) + 1/(4(w+i)).")
    para(doc, "Расстояния от z₀ до полюсов:")
    form(doc, "|z₀ + 1| = |4+i| = √17,   |z₀ − 3| = |i| = 1.")
    para(doc, "Три области (как на чертеже в тетради):")
    form(doc, "1) |w| < 1;   2) 1 < |w| < √17;   3) |w| > √17.")
    pic(doc, "rings_task12.png", Cm(11))

    para(doc, "1) |w| < 1:", bold=True)
    form(doc, "1/(w+i) = 1/i · 1/(1 + w/i) = −i Σ_{n=0}^∞ (−1)^n (w/i)^n,")
    form(doc, "1/(w+4+i) = 1/(4+i) Σ_{n=0}^∞ (−1)^n w^n/(4+i)^n.")
    form(
        doc,
        "f = Σ_{n=0}^∞ [ 3(−1)^n /(4(4+i)^{n+1}) + (−1)^n i^{−n−1}/4 ] w^n.",
    )

    para(doc, "2) 1 < |w| < √17:", bold=True)
    form(doc, "1/(w+i) = 1/w · 1/(1 + i/w) = Σ_{n=0}^∞ (−1)^n i^n w^{−n−1},")
    form(doc, "1/(w+4+i) — как в диске (ряд по положительным степеням w).")
    form(
        doc,
        "f = (3/4) Σ (−1)^n w^n/(4+i)^{n+1} + (1/4) Σ (−1)^n i^n w^{−n−1}.",
    )

    para(doc, "3) |w| > √17:", bold=True)
    form(doc, "1/(w+4+i) = 1/w · 1/(1+(4+i)/w) = Σ (−1)^n (4+i)^n w^{−n−1},")
    form(doc, "1/(w+i) = Σ (−1)^n i^n w^{−n−1}.")
    form(
        doc,
        "f = Σ_{n=0}^∞ (−1)^n [ (3/4)(4+i)^n + (1/4)i^n ] w^{−n−1}.",
    )
    ans(doc, "три разложения в областях |w|<1, 1<|w|<√17, |w|>√17 (см. выше).")

    # ===== 13 =====
    task(doc, "Задача 13. Разложить z² sin(π(z+1)/z) в ряд Лорана около z₀ = 0.")
    para(doc, "Упростим аргумент (как с sin((2z−2)/(z+2)) в практике):")
    form(doc, "π(z+1)/z = π + π/z,")
    form(doc, "sin(π + π/z) = −sin(π/z),")
    form(doc, "f(z) = − z² sin(π/z).")
    form(doc, "sin w = Σ_{k=0}^∞ (−1)^k w^{2k+1}/(2k+1)!,")
    form(doc, "sin(π/z) = Σ_{k=0}^∞ (−1)^k π^{2k+1}/((2k+1)! z^{2k+1}).")
    form(doc, "f(z) = Σ_{k=0}^∞ (−1)^{k+1} π^{2k+1}/(2k+1)! · z^{1−2k},  0 < |z| < ∞.")
    para(doc, "Бесконечно много отрицательных степеней ⇒ существенно особая точка z = 0.")
    ans(doc, "Σ_{k=0}^∞ (−1)^{k+1} π^{2k+1}/(2k+1)! · z^{1−2k}.")

    # ===== 14 =====
    task(
        doc,
        "Задача 14. Тип особой точки z = 0 для (sin 8z − 6z)/(cos z − 1 + z²/2).",
    )
    para(doc, "Разложения Тейлора (как в практике с (e^z−1)/(sin z − z + z³/6)):")
    form(doc, "sin 8z = 8z − (8z)³/3! + (8z)⁵/5! − …")
    form(doc, "sin 8z − 6z = 2z − (256/3)z³ + (4096/15)z⁵ − …")
    para(doc, "⇒ нуль числителя порядка 1.")
    form(doc, "cos z = 1 − z²/2! + z⁴/4! − z⁶/6! + …")
    form(doc, "cos z − 1 + z²/2 = z⁴/24 − z⁶/720 + …")
    para(doc, "⇒ нуль знаменателя порядка 4.")
    form(doc, "порядок полюса = 4 − 1 = 3.")
    para(doc, "Главная часть: f(z) = 48/z³ + …")
    ans(doc, "полюс 3-го порядка.")

    # ===== 15 =====
    task(
        doc,
        "Задача 15. Изолированные особые точки e^{1/z}/((e^z−1)(1−z)³) и их тип.",
    )
    para(doc, "1) z = 0:", bold=True)
    para(
        doc,
        "e^{1/z} — существенно особая; 1/(e^z−1) — простой полюс (e^z−1 ∼ z); "
        "(1−z)³ ≠ 0. Итог: существенно особая точка.",
    )
    para(doc, "2) z = 2πin, n ∈ ℤ, n ≠ 0:", bold=True)
    para(
        doc,
        "простые нули e^z − 1; e^{1/z} голоморфна и ≠ 0; (1−z)³ ≠ 0. "
        "Итог: простые полюсы.",
    )
    para(doc, "3) z = 1:", bold=True)
    para(
        doc,
        "(1−z)³ — нуль порядка 3 в знаменателе; e−1 ≠ 0; e^{1/z}|_{z=1} = e. "
        "Итог: полюс 3-го порядка.",
    )
    para(doc, "4) z = ∞:", bold=True)
    para(doc, "полюсы 2πin накапливаются на ∞ ⇒ ∞ — неизолированная особая точка.")
    ans(
        doc,
        "0 — существенно особая; 1 — полюс 3-го порядка; "
        "2πin (n≠0) — простые полюсы; ∞ — неизолированная.",
    )

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(16)
    r = p.add_run("— конец —")
    font(r, italic=True)

    doc.save(OUT_FILE)
    print(f"Saved: {OUT_FILE}")


if __name__ == "__main__":
    build()
