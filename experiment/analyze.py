"""Довірчі інтервали, критерій Велча та d Коена для медіан прогонів."""
import csv
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306,
        2.262, 2.228, 2.201, 2.179, 2.160, 2.145)


def critical(df):
    return T975[min(len(T975), max(1, math.floor(df))) - 1]


def welch(a, b):
    diff = statistics.mean(a) - statistics.mean(b)
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    var = va + vb
    if not var:
        return diff, None, None, None, None, None
    df = var**2 / (va**2 / (len(a)-1) + vb**2 / (len(b)-1))
    cutoff = critical(df)
    half = cutoff * math.sqrt(var)
    return diff, diff-half, diff+half, diff/math.sqrt(var), df, cutoff


def main():
    with (RESULTS / "experiment.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 16 or {int(row["run"]) for row in rows} != set(range(1, 17)):
        raise SystemExit("Потрібні 16 різних прогонів основної серії.")
    groups = {name: [row for row in rows if row["variant"] == name] for name in "AB"}
    if any(len(group) != 8 for group in groups.values()):
        raise SystemExit("Потрібно по 8 прогонів A та B.")
    a, b = ([float(row["median_ms"]) for row in groups[name]] for name in "AB")
    ma = statistics.mean(a)
    if any(not math.isfinite(x) or x < 0 for x in a+b) or ma <= 0:
        raise SystemExit("Некоректні медіани прогонів.")

    lines = ["| Варіант | n | Середня медіана, мс | s, мс | ДІ 95 %, мс | Середня частка отриманих, % | p95 за прогонами, мс |",
             "| --- | ---: | ---: | ---: | --- | ---: | --- |"]
    coverage = {}
    exceeds = {}
    for name, x in zip("AB", (a, b)):
        group = groups[name]
        mean, sd = statistics.mean(x), statistics.stdev(x)
        half = critical(7) * sd / math.sqrt(8)
        coverage[name] = statistics.mean(float(row["shown_pct"]) for row in group)
        tails = [float(row["p95_ms"]) for row in group]
        exceeds[name] = sum(p95 > 500 for p95 in tails)
        lines.append(f"| {name} | 8 | {mean:.2f} | {sd:.2f} | {mean-half:.2f} … {mean+half:.2f} | "
                     f"{coverage[name]:.2f} | {min(tails):.2f} … {max(tails):.2f} |")

    diff, low, high, t, df, cutoff = welch(a, b)
    pooled = math.sqrt((statistics.variance(a) + statistics.variance(b)) / 2)
    effect = f"{diff/pooled:.2f}" if pooled else "не визначено"
    _, threshold_low, _, _, _, _ = welch([.70 * x for x in a], b)
    cover_diff = coverage["B"] - coverage["A"]
    reject = t is not None and abs(t) > cutoff
    supported = reject and threshold_low is not None and threshold_low >= 0 and cover_diff >= 0
    lines += ["", f"- Різниця середніх медіан A − B: {diff:.2f} мс.",
              f"- Розмір ефекту Коена d: {effect}.",
              f"- Оцінка відносного зменшення: {diff/ma:.2%}.",
              f"- Зміна середньої частки отриманих станів B − A: {cover_diff:+.2f} в. п.",
              f"- p95 понад 500 мс до отримання клієнтом: A — {exceeds['A']}/8, B — {exceeds['B']}/8."]
    if t is not None:
        lines += [f"- ДІ 95 % для A − B: {low:.2f} … {high:.2f} мс.",
                  f"- Велч: t = {t:.2f}, ν = {df:.2f}, критичне значення {cutoff:.3f}. "
                  f"H₀ {'відхилено' if reject else 'не відхилено'}."]
    else:
        lines.append("- Критерій Велча не визначено через нульовий розкид.")
    if threshold_low is not None:
        lines.append(f"- Нижня межа 95 % ДІ для 0,70 μA − μB: {threshold_low:.2f} мс.")

    verdict = ("За цих умов результати підтримують адаптовану гіпотезу для SSE."
               if supported else "За цих умов усі критерії адаптованої гіпотези для SSE не підтверджено.")
    interval = f" (ДІ 95 %: {low:.2f} … {high:.2f} мс)" if low is not None else ""
    conclusion = (f"{verdict} Різниця A − B становить {diff:.2f} мс{interval}, "
                  f"відносне зменшення — {diff/ma:.2%}, d — {effect}, зміна частки "
                  f"отриманих станів — {cover_diff:+.2f} в. п. Опитування потребує до "
                  "5 HTTP-запитів/с на клієнта. SSE підтримує довготривале з’єднання "
                  "й потребує обробки перепідключення. Для висновку щодо першого кадру "
                  "3D-сцени та повної NFR-02 потрібне окреме вимірювання.")
    report = "\n".join(lines)
    doc = ROOT / "docs" / "experiment.md"
    base, sep, _ = doc.read_text(encoding="utf-8-sig").partition("\n## Результати\n")
    if not sep:
        raise SystemExit("У docs/experiment.md відсутній заголовок «Результати».")
    (RESULTS / "experiment.md").write_text(
        "# Результати експерименту Г-01\n\n" + report + "\n\n" + conclusion + "\n",
        encoding="utf-8",
    )
    doc.write_text(base.rstrip() + "\n\n## Результати\n\n"
                   "[Дані CSV](../results/experiment.csv) · [Звіт](../results/experiment.md)\n\n"
                   + report + "\n\n## Висновок\n\n" + conclusion + "\n", encoding="utf-8")
    print(report + "\n\n" + conclusion)


if __name__ == "__main__":
    main()
