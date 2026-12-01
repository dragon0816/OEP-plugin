---
name: scope-like
description: Matching rules for the fictional oscilloscope-like instrument line. Compares bandwidth, sample rate, rise time, channel count, record length and protocol decode against measurement requirements.
productLine: scope-like
version: "1.0.0"
productTypes: [instrument, option, solution]
parameters:
  # Bandwidth needs 25 % headroom over the required value for a full match.
  - requirement: bandwidth
    spec: analog_bandwidth
    unit: MHz
    rule: ">="
    margin: 1.25
  - requirement: sample_rate
    spec: max_sample_rate
    unit: GS/s
    rule: ">="
    margin: 2
  - requirement: rise_time
    spec: rise_time
    unit: ns
    rule: "<="
    margin: 1.2
  - requirement: channels
    spec: analog_channels
    unit: ch
    rule: ">="
  - requirement: record_length
    spec: record_length
    unit: Mpts
    rule: ">="
    partialFloor: 0.5
  - requirement: protocol_decode
    spec: protocol_decode
    rule: includes
judgment:
  model: optional
  maxCases: 24
---

# Scope-like matching guidance

The program has already compared the numbers. You see only cases where at least one parameter met the
requirement without the headroom (partial) or the product card has no value for a parameter (missing).
Decide `full`, `partial` or `none` and give one sentence that names the parameters you weighed.

- **Bandwidth and rise time go together.** If bandwidth meets the requirement without the 25 % headroom
  but rise time has headroom, a full match is reasonable for single-shot switching measurements. Without
  rise time data, stay at partial.
- **Sample rate.** Below twice the required rate the instrument still captures the signal, but edge
  timing is less certain. Keep partial unless the requirement names an equivalent-time method.
- **Channel count.** Never upgrade a channel shortfall. A requirement for eight channels is not met by a
  four-channel unit, even when two units could be combined; say "needs two units" in the reason instead.
- **Missing record length or decode data.** Do not assume a value. Keep partial and say which spec is
  missing so the product owner can add it to the card.
- **Options.** An option card covers only the parameters it lists. Do not credit the base instrument's
  other specs to the option.
