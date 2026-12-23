"""What a series would look like if its 2017-2019 growth had simply continued.

Fits a constant growth rate plus a calendar-month pattern (log-linear least squares)
to the three years before the pandemic, then extends it. It is a reference line, not a forecast, and
a gap above it does not show that AI is the cause.
"""
import math

# The same window for every series, so none is chosen to flatter a result.
HEADLINE = ("2017-01", "2019-12")
ALTERNATIVES = [("2017-01", "2021-12"), ("2019-01", "2021-12")]
CHATGPT = "2022-11"


def _index(month):
    year, mon = map(int, month.split("-"))
    return year * 12 + mon - 1


def fit(values, window=HEADLINE):
    """values: {month: count}. Returns a function from month to expected count."""
    points = [(_index(m), math.log(v)) for m, v in values.items() if window[0] <= m <= window[1]]
    if len(points) < 24:
        raise ValueError("a baseline needs at least two years of data")
    # Least squares with one level per calendar month and one shared growth rate.
    # Fitting them together stops a strong month from tilting the growth rate.
    level = {}
    for calendar_month in range(12):
        group = [(x, y) for x, y in points if x % 12 == calendar_month]
        level[calendar_month] = (sum(x for x, _ in group) / len(group), sum(y for _, y in group) / len(group))
    centred = [(x - level[x % 12][0], y - level[x % 12][1]) for x, y in points]
    slope = sum(x * y for x, y in centred) / sum(x * x for x, _ in centred)

    def expected(month):
        x = _index(month)
        mean_x, mean_y = level[x % 12]
        return math.exp(mean_y + slope * (x - mean_x))

    return expected


def multiple(values, window=HEADLINE, months=3):
    """Latest months' total divided by what the baseline expected for them."""
    expected = fit(values, window)
    recent = sorted(values)[-months:]
    return sum(values[m] for m in recent) / sum(expected(m) for m in recent)


def multiple_range(values):
    """Lowest and highest multiple across the baseline windows, to show sensitivity."""
    results = [multiple(values, w) for w in [HEADLINE, *ALTERNATIVES]]
    return min(results), max(results)


def placebo(values):
    """Multiple for the year before ChatGPT. Should be near 1 if the trend is a fair guide."""
    return multiple({m: v for m, v in values.items() if m < CHATGPT}, months=12)
