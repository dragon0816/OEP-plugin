---
name: probe-like
description: Matching rules for the fictional probe-like accessory line (high-voltage differential, isolated and current probes). Compares voltage and current ranges, bandwidth, rise time and common-mode rejection.
productLine: probe-like
version: "1.0.0"
productTypes: [instrument, option, solution]
parameters:
  - requirement: differential_voltage
    spec: differential_range
    unit: V
    rule: range-contains
    margin: 1.2
  - requirement: common_mode_voltage
    spec: common_mode_range
    unit: V
    rule: range-contains
    margin: 1.1
  - requirement: current
    spec: current_range
    unit: A
    rule: range-contains
    margin: 1.2
  - requirement: bandwidth
    spec: bandwidth
    unit: MHz
    rule: ">="
    margin: 1.5
  - requirement: rise_time
    spec: rise_time
    unit: ns
    rule: "<="
    margin: 1.2
  - requirement: cmrr
    spec: cmrr
    unit: dB
    rule: ">="
    partialFloor: 0.9
judgment:
  model: optional
  maxCases: 24
---

# Probe-like matching guidance

The program has already compared the numbers. You see only cases where a parameter met the requirement
without headroom (partial) or the product card has no value for it (missing). Decide `full`, `partial` or
`none` and give one sentence naming the parameters you weighed.

- **Voltage range is a safety limit.** Never upgrade a voltage range that does not cover the required
  range. If it covers the range without the 20 % headroom, keep partial and mention derating.
- **Common-mode rejection drops with frequency.** If the card gives CMRR without a frequency condition,
  treat it as missing for fast switching requirements and stay at partial.
- **Bandwidth of a probe limits the whole system.** When the probe meets the bandwidth only without
  headroom, keep partial unless the requirement is a low-frequency measurement such as ripple.
- **Current probes.** A partial range overlap is not enough for fault-current capture; keep partial and
  say what share of the range is covered.
- **Missing data.** Do not assume values from similar products. Name the missing spec in the reason.
