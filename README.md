# ESP32 Battery & Current Monitor

A team course project at IEM Kolkata (November 2026) to monitor LiPo battery voltage and load current with an ESP32.

<details open>
<summary>Jump to a section</summary>

[Overview](#overview-and-goal) · [Hardware](#hardware) · [System diagram](#system-overview) · [Sensing](#sensing-chain) · [Control logic](#control-logic) · [Wiring](#wiring-and-pins) · [Validation](#validation-and-bring-up) · [Build](#build-and-flash) · [Team](#team-and-my-contribution) · [TODOs](#remaining-todos)

</details>

## Overview and Goal

The monitor reads battery voltage through an ADC resistor divider and load current through an ACS712-20A Hall-effect sensor. An I2C OLED presents status, while an LED and buzzer provide status indications. A logic-level MOSFET switches the load. The firmware uses rule-based state logic and locks out the load when battery voltage is low.

This repository is being prepared from the available project notes. **The ESP32 project firmware was not present in the inspected folder.** The existing `first.cpp` is a generic C++ console example, not monitor firmware; it has been left unchanged. Add the actual project code under `firmware/` before presenting this repository as a buildable implementation.

## System Overview

[![Conceptual ESP32 monitor system overview](docs/diagrams/system-overview.svg)](docs/diagrams/system-overview.svg)

*Functional blocks only: this is not a wiring schematic. Exact connections, pins, and component values still need verification.*

## Hardware

| Component | Purpose |
| --- | --- |
| ESP32 | Reads sensor signals and runs the rule-based control logic |
| LiPo battery | Battery under monitoring |
| Resistor divider | Scales battery voltage for the ESP32 ADC |
| ACS712-20A Hall current sensor | Measures load current |
| Level-scaling resistor divider | Scales the ACS712 output for the ESP32 ADC |
| I2C OLED display | Displays readings/status |
| LED and buzzer | Status indicators |
| Logic-level MOSFET | Switches the load |

## Sensing Chain

[![Conceptual battery-voltage and current sensing chain](docs/diagrams/sensing-chain.svg)](docs/diagrams/sensing-chain.svg)

*Conceptual calculation flow only. It does not specify the project resistor values, ADC settings, or calibration timing.*

### Battery voltage

The battery is connected to the ADC through a resistor divider. For an upper resistor `Rtop` and lower resistor `Rbottom`, the divider node voltage is:

<details>
<summary>Show voltage conversion equations</summary>

`Vadc = Vbattery * Rbottom / (Rtop + Rbottom)`

Recover the battery voltage from the ADC node voltage with:

`Vbattery = Vadc * (Rtop + Rbottom) / Rbottom`

</details>

TODO: Fill in `Rtop`, `Rbottom`, the ESP32 ADC configuration/conversion used by the firmware, and any calibration factor. Confirm the divider and ADC input are within their allowed voltage ranges.

### Load current

The ACS712 produces an analog output that changes with current. A second divider scales that output before it reaches the ESP32 ADC. For scaling resistors `Rscale_top` and `Rscale_bottom`:

<details>
<summary>Show current conversion equations</summary>

`Vadc = Vsensor * Rscale_bottom / (Rscale_top + Rscale_bottom)`

`Vsensor = Vadc * (Rscale_top + Rscale_bottom) / Rscale_bottom`

Current is calculated relative to the zero-current output voltage:

`I = (Vsensor - Vzero) / Sensitivity`

</details>

TODO: Fill in both scaling-resistor values, the ACS712 sensitivity used (with its source/variant), the ADC conversion details, and the expected current sign convention.

### Zero-offset calibration

With no load current flowing, sample the ACS712 output multiple times and average the samples. Treat that average as `Vzero`. Subtract `Vzero` from later sensor readings before converting the difference to current; this compensates for the sensor's zero-current output offset. The exact sample count and when calibration runs must be confirmed from the firmware.

TODO: Record the implemented sample count, calibration timing, measured zero-current ADC/voltage value, and whether the firmware stores or recalculates the offset.

## Control Logic

The known behavior is rule-based state logic with a low-voltage load lockout. The diagram below is conceptual; replace the state labels and recovery path with the exact implementation once the firmware is added.

```mermaid
stateDiagram-v2
    [*] --> Monitoring
    Monitoring --> LoadLockedOut: Battery voltage below threshold
    LoadLockedOut --> Monitoring: TODO: confirmed recovery condition
    Monitoring --> Monitoring: Battery voltage at/above threshold
```

TODO: Document the lockout threshold, the state names, the MOSFET/indicator behavior in each state, and the condition for leaving lockout. Do not fill these from assumptions; read them from the firmware or project measurements.

## Wiring and Pins

| Signal / device | ESP32 pin or connection | Notes |
| --- | --- | --- |
| Battery divider output | TODO | ADC pin not available in inspected files |
| ACS712 scaled output | TODO | ADC pin not available in inspected files |
| OLED SDA | TODO | I2C pin not available in inspected files |
| OLED SCL | TODO | I2C pin not available in inspected files |
| LED | TODO | Pin not available in inspected files |
| Buzzer | TODO | Pin not available in inspected files |
| MOSFET gate/control | TODO | Pin not available in inspected files |
| Grounds and power rails | TODO | Add the verified wiring and supply details |

The system overview above shows functional relationships only. TODO: Add a verified wiring diagram with actual pin assignments under `docs/diagrams/` and a clear photo of the assembled hardware under `docs/images/` when available.

## Validation and Bring-Up

During bring-up, the displayed battery voltage did not match the real value. The ADC divider node was probed, a wiring error was found, and the wiring was corrected. Add the verified measurements below to document the before/after behavior; no readings were included in the available project notes.

| Test point / condition | Multimeter reference | Displayed reading | Difference / notes |
| --- | --- | --- | --- |
| Before wiring correction | TODO | TODO | TODO |
| After wiring correction | TODO | TODO | TODO |

TODO: Record units, measurement conditions, meter reference points, and readings. Add any additional validation procedure and observed results only after testing.

## Build and Flash

The available `first.cpp` is a generic desktop console program and does not identify the ESP32 framework, board configuration, dependencies, or flashing process. Build and flash instructions cannot be inferred reliably until the actual firmware is added.

- TODO: Identify the framework and toolchain (Arduino IDE, PlatformIO, or other).
- TODO: Add the exact board/target and required libraries.
- TODO: Add verified build and upload steps, including any required configuration.

## What I Learned

- A displayed sensor value should be checked against the physical signal at the ADC input; probing the divider node helped locate the voltage mismatch.
- Divider ratios and ADC input scaling are part of the measurement chain and must be verified together.
- A zero-current baseline is needed to account for the ACS712 output offset when calculating current.
- A low-voltage lockout can be represented as an explicit rule in the load-control state logic.

## Team and My Contribution

Team: 5 students, IEM Kolkata. Course project, November 2026.

My contribution: **TODO: Describe the specific hardware, firmware, testing, or documentation work you personally completed.**

## Remaining TODOs

- [ ] Add the actual ESP32 firmware under `firmware/`; confirm the existing console example is not project firmware.
- [ ] Add project and hardware photos under `docs/images/`.
- [ ] Add a verified wiring diagram with actual pin assignments under `docs/diagrams/`.
- [ ] Fill in divider values, ADC configuration/scaling, ACS712 sensitivity, calibration details, lockout threshold, state behavior, and recovery condition.
- [ ] Read the real pin assignments from the firmware and complete the wiring/pin table.
- [ ] Record multimeter reference and displayed readings before and after the wiring correction.
- [ ] Identify the framework, board target, dependencies, and verified build/flash steps.
- [ ] Describe your personal contribution to the five-person team.
- [ ] Replace the MIT license holder placeholder in `LICENSE`.
