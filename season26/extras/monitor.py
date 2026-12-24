"""Closed minute windows. Missing observations never count as successful requests."""

from __future__ import annotations

from fractions import Fraction
from venue import BP, EDGES_MS, exact, integer, items, require


def rolling(rows, width, end, conf):
    if end < width:
        return {"state": "warming"}
    selected = rows[end - width : end]
    if any(r.get("total") is None for r in selected):
        return {"state": "missing"}
    if any(r["age_s"] > 2 * conf["period_s"] for r in selected):
        return {"state": "stale"}
    total = sum(r["total"] for r in selected)
    bad = sum(r["bad"] for r in selected)
    if not total:
        return dict(state="quiet", total=0, bad=0)
    # 聚合后再相除，避免把每分钟的百分比作简单平均。
    burn = Fraction(bad * BP, total * (BP - conf["objective_bp"]))
    return dict(
        state="ok" if total >= width * conf["min_per_minute"] else "low",
        total=total,
        bad=bad,
        burn=float(burn),
        high=burn >= conf["burn_threshold"],
    )


def replay(conf):
    exact(
        conf,
        "objective_bp short_minutes long_minutes min_per_minute burn_threshold hold_minutes period_s windows",
    )
    integer(conf["objective_bp"], "合格目标基点", 1, BP - 1)
    short = integer(conf["short_minutes"], "短窗", 1, 60)
    long = integer(conf["long_minutes"], "长窗", short + 1, 1440)
    integer(conf["min_per_minute"], "每分钟最低样本数", 1)
    integer(conf["burn_threshold"], "燃烧门槛", 1)
    integer(conf["period_s"], "抓取周期", 1)
    hold = integer(conf["hold_minutes"], "持续时长")
    rows = {}
    for r in items(conf["windows"], "分钟窗口"):
        exact(r, "minute total bad age_s")
        t = integer(r["minute"], "分钟", 1, 1440)
        require(t not in rows, "分钟重复")
        integer(r["age_s"], "样本年龄")
        if r["total"] is None:
            require(r["bad"] is None, "缺失窗口中的坏票也必须缺失")
        else:
            n = integer(r["total"], "窗口总数")
            integer(r["bad"], "坏票数", 0, n)
        rows[t] = r
    minutes = [rows.get(t, {}) for t in range(1, max(rows) + 1)]
    records = []
    since = None
    incident = False
    for t in range(1, len(minutes) + 1):
        a, b = (rolling(minutes, size, t, conf) for size in (short, long))
        states = {a["state"], b["state"]}
        reason = next(
            (s for s in ("missing", "stale", "warming", "quiet", "low") if s in states), None
        )
        emit = None
        if reason:
            # 不完整窗口打断 pending，不因证据消失就向值班员宣告恢复。
            since = None
            state = reason
        elif a["high"] and b["high"]:
            if since is None:
                since = t
            if t - since >= hold:
                state = "firing"
                if not incident:
                    emit = "open"
                incident = True
            else:
                state = "pending"
        else:
            since = None
            state = "normal"
            if incident:
                emit = "resolve"
            incident = False
        records.append(
            dict(minute=t, short=a, long=b, state=state, notify=emit, unresolved=incident)
        )
    return records


def metrics(report, tick, rounds):
    """静态快照。调用只读，不在抓取时自增。轮数由调用方按单调时钟提供。"""
    integer(rounds, "实验轮数")
    lines = []

    def head(name, kind, meaning):
        lines.extend((f"# HELP {name} {meaning}", f"# TYPE {name} {kind}"))

    def point(name, value, labels=""):
        tag = "{" + labels + "}" if labels else ""
        lines.append(f"{name}{tag} {value}")

    versions = ("baseline", "expanded")
    for name, field, help_text in [
        ("venue_requests_total", "ingress", "Final requests including failed deliveries."),
        ("venue_attempts_total", "attempts", "Executions after event deduplication."),
        ("venue_success_total", "success", "Final successful HTTP responses."),
        ("venue_qualified_total", "good", "Successful, timely and correct deliveries."),
        ("venue_bad_total", "bad", "Requests failing at least one quality check."),
        ("venue_cost_fen_total", "total_fen", "All simulated charges in fen."),
    ]:
        head(name, "counter", help_text)
        for mode in versions:
            record = report[mode]
            value = record["bill" if field == "total_fen" else "stats"][field]
            point(name, rounds * value, f'version="{mode}"')
    head("venue_seconds", "histogram", "Final latency of successful HTTP responses in seconds.")
    for mode in versions:
        tag = f'version="{mode}"'
        stats = report[mode]["stats"]
        limits = [str(t / 1000) for t in EDGES_MS] + ["+Inf"]
        for edge, n in zip(limits, stats["buckets"], strict=True):
            point("venue_seconds_bucket", rounds * n, tag + f',le="{edge}"')
        point("venue_seconds_count", rounds * stats["success"], tag)
        point("venue_seconds_sum", rounds * stats["sum_ms"] / 1000, tag)
    head("venue_waiting", "gauge", "Queued requests at the end of a closed batch.")
    for mode in versions:
        point("venue_waiting", 0, f'version="{mode}"')
    head(
        "venue_trace_stage_seconds",
        "gauge",
        "Example trace duration per stage, not a population metric.",
    )
    for mode in versions:
        for stage, value in report[mode]["trace"]["durations_ms"].items():
            point("venue_trace_stage_seconds", value / 1000, f'version="{mode}",stage="{stage}"')

    head("venue_replay_minute", "gauge", "Logical minute of the independent SLO simulation.")
    point("venue_replay_minute", tick["minute"])
    head(
        "venue_window_ready",
        "gauge",
        "Both closed windows have adequate traffic and fresh observations.",
    )
    point("venue_window_ready", int(tick["state"] in ("normal", "pending", "firing")))
    head("venue_observation_gap", "gauge", "Missing or stale minute in either window.")
    point("venue_observation_gap", int(tick["state"] in ("stale", "missing")))
    head("venue_low_traffic", "gauge", "Below the traffic floor or no requests.")
    point("venue_low_traffic", int(tick["state"] in ("low", "quiet")))
    head(
        "venue_slo_burn_ratio",
        "gauge",
        "Observed bad rate divided by allowed bad rate for a closed window.",
    )
    for window in ("short", "long"):
        if "burn" in tick[window]:
            point("venue_slo_burn_ratio", tick[window]["burn"], f'window="{window}"')
    return "\n".join(lines) + "\n"
