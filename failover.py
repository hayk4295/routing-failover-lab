"""Replay route changes on an offline, symmetric, weighted link model."""
import argparse
import heapq
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(value, keys, label):
    require(isinstance(value, dict) and set(value) == set(keys.split()),
            f"{label}: expected fields {keys}")


def token(value):
    return isinstance(value, str) and bool(value) and len(value) <= 64 and all(
        c.isascii() and (c.isalnum() or c in "-_") for c in value
    )


def number(value, low=0):
    return type(value) is int and low <= value <= 10**9


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key}")
        result[key] = value
    return result


def validate(data):
    fields(data, "nodes links source target end events", "scenario")
    nodes = data["nodes"]
    require(isinstance(nodes, list) and all(map(token, nodes)) and
            len(nodes) == len(set(nodes)), "nodes must be unique identifiers")
    root, target = data["source"], data["target"]
    require(token(root) and token(target) and root in nodes and target in nodes and
            root != target, "source and target must be distinct known nodes")
    end = data["end"]
    require(number(end, 1), "end must be a positive integer second")
    require(isinstance(data["links"], list), "links must be an array")
    links = {}
    for item in data["links"]:
        fields(item, "id a b cost", "link")
        key, a, b, cost = (item[k] for k in ("id", "a", "b", "cost"))
        require(token(key) and key not in links, "link IDs must be identifiers and unique")
        require(token(a) and token(b) and a in nodes and b in nodes and a != b,
                f"link {key} must connect two different known nodes")
        require(number(cost, 1), f"link {key} cost must be a positive integer")
        links[key] = (a, b, cost)
    require(isinstance(data["events"], list), "events must be an array")
    groups = {}
    for event in data["events"]:
        fields(event, "time link state", "event")
        when, key, state = (event[k] for k in ("time", "link", "state"))
        require(number(when, 1) and when < end, "event time must be between 0 and end")
        require(token(key) and key in links, "event link must be a known link ID")
        require(state in ("up", "down"), "event state must be up or down")
        group = groups.setdefault(when, {})
        require(key not in group, f"duplicate event for {key} at {when}s")
        group[key] = state
    return links, groups


def route(links, down, source, target):
    graph = {}
    for key, (a, b, cost) in links.items():
        if key not in down:
            graph.setdefault(a, []).append((b, key, cost))
            graph.setdefault(b, []).append((a, key, cost))
    queue = [(0, (), (source,))]
    visited = set()
    while queue:
        cost, keys, nodes = heapq.heappop(queue)
        current = nodes[-1]
        if current in visited:
            continue
        visited.add(current)
        if current == target:
            return {"cost": cost, "links": list(keys), "nodes": list(nodes)}
        for other, key, weight in graph.get(current, ()):
            if other not in visited:
                heapq.heappush(queue, (cost + weight, keys + (key,), nodes + (other,)))
    return None


def replay(data):
    links, groups = validate(data)
    down = set()
    source, target = data["source"], data["target"]
    primary = route(links, down, source, target)
    rows = []
    totals = dict.fromkeys(("primary", "fallback", "unavailable"), 0)
    times = [0, *sorted(groups), data["end"]]
    for when, until in zip(times, times[1:]):
        changes = groups.get(when, {})
        for key, state in changes.items():
            if state == "down":
                down.add(key)
            else:
                down.discard(key)
        selected = route(links, down, source, target)
        status = ("unavailable" if selected is None else
                  "primary" if selected == primary else "fallback")
        totals[status] += until - when
        rows.append({"start": when, "end": until, "status": status, "route": selected,
                     "link_events": dict(sorted(changes.items()))})
    return {"source": source, "target": target, "intervals": rows, "totals_seconds": totals}


def render(report):
    lines = [f"{report['source']} → {report['target']}"]
    for row in report["intervals"]:
        route_info = row["route"]
        path = ((" → ".join(route_info["nodes"]) +
                 f" (cost {route_info['cost']}; links: {', '.join(route_info['links'])})")
                if route_info else "no modeled route")
        lines.append(f"[{row['start']}, {row['end']})s {row['status']}: {path}")
    lines.append("Totals: " + ", ".join(f"{k}={v}s" for k, v in report["totals_seconds"].items()))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path, help="local JSON scenario")
    parser.add_argument("--json", action="store_true", help="emit the full replay as JSON")
    args = parser.parse_args()
    try:
        data = json.loads(args.scenario.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)
        report = replay(data)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Invalid scenario: {exc}\n")
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
