# Adaptive Safety Framework

A policy engine that adapts an AI system's safety posture to observed
deployment experience — escalate fast, de-escalate carefully.

## How it works
1. **Incident reports** (`{"t": days_ago, "severity": 1..5}`) feed a risk
   signal: recency-weighted (14-day half-life), severity-superlinear,
   saturating in [0, 1].
2. **Levels** map risk bands to postures with concrete actions
   (rate limits, human review, pausing autonomy).
3. **Hysteresis**: escalation is immediate; de-escalation requires risk to
   fall clearly below the lower level's boundary, so the posture cannot flap
   on noise.

## Usage
```bash
python adaptive_safety.py data/incidents.jsonl            # default policy
python adaptive_safety.py incidents.jsonl --config my.json # custom levels
```

Library:
```python
from adaptive_safety import Policy, SafetyMonitor
monitor = SafetyMonitor(Policy.from_dict(config))
posture = monitor.feed(incidents)   # {"risk": .., "level": .., "actions": [...]}
```

## Tests
```bash
python -m unittest discover -v
```

## CI
Actions runs tests + a CLI smoke test on every push.

## Docker
```bash
docker build -t adaptive-safety .
docker run --rm -v "$PWD/data:/data" adaptive-safety /data/incidents.jsonl
```

## Honest limitations
The risk signal is a heuristic, not a calibrated probability. Tune the
half-life and severity weights to your incident cadence, and review level
boundaries after any real escalation.

## License
MIT
