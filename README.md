# Routing Failover Lab

Reconstruct how a link outage changes the lowest-cost path between an office and an app. The CLI is an offline, read-only model using local JSON. It never sends packets, observes live interfaces, or changes routes.

## Try it

With Python 3.10+ in this directory:

```sh
python failover.py office.example.json
python failover.py office.example.json --json
python -m unittest -v
```

The example starts on the fiber route (cost 2). At 30 seconds it falls back to radio (cost 6); at 75 seconds both office uplinks are down. Radio returns at 100 seconds and fiber at 130. The report totals 80 seconds primary, 75 fallback, and 25 unavailable over 180 observed seconds. A modeled outage still produces a successful report (exit 0). Invalid input exits 2.

Input uses distinct node and link identifiers, undirected links with positive integer costs, and whole seconds from the start. Links start up. Multiple changes at the same time take effect together; contradictory entries for the same link and time are rejected. Equal-cost routes use lexicographic link-ID order for repeatability. A scenario can have no route even before any events. Intervals use an inclusive start and exclusive end; observation stops at `end`.

## Practice

Copy the example. In the copy, change the radio recovery at 100 seconds to 90 seconds. Predict how the unavailable and fallback totals move before you rerun the report: they should become 15 and 85 seconds respectively, with primary time unchanged. Then add a down event for `core-app` at 110 seconds. Explain why fiber returning no longer restores the original route without that second link.

This models immediate path selection on a symmetric graph, not routing-protocol convergence, equal-cost load balancing, packet loss during transition, or application reachability.
