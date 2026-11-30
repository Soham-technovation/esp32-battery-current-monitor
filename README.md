# Agentic Power-Aware Embedded Controller

An ESP32-based battery-aware load controller for monitoring LiPo voltage and load current, displaying operating status on an OLED, and switching an external load with an N-channel MOSFET.

**Institution:** Institute of Engineering & Management, Kolkata (University of Engineering & Management affiliation)
**Course:** Microcontroller & Microprocessor, B.Tech. ECE, 5th Semester
**Academic session:** 2026–2027
**Project report:** `Multi_Agent_Embedded_Engineering_Project_Report.docx (1).pdf`

> ⚠️ This is an educational prototype, not a certified battery-management or safety system. Reported measurements are preliminary until independently calibrated and verified.

## Overview

The controller samples battery voltage and an ACS712 current-sensor output, estimates the corresponding values, selects a displayed operating state, and controls an external load. “Agentic” describes deterministic, rule-based autonomous sensing and action in this project; it does not mean an LLM or machine-learning agent.

## Features

- Battery-voltage monitoring through a resistor divider
- Load-current estimation with ACS712ELC-20A
- 128×64 I²C OLED status display
- Three mode LEDs and buzzer feedback
- Low-side N-channel MOSFET load switching
- ACTIVE, NORMAL, and LOW POWER demonstration states
- Independent 3.0 V load cutoff
- 115200-baud serial diagnostics

## System architecture

[![System architecture](docs/diagrams/figure-1-system-architecture.png)](docs/diagrams/figure-1-system-architecture.png)

**Data flow:** LiPo battery → voltage divider and ACS712 → ESP32 ADC and firmware logic → OLED, LEDs, buzzer, and MOSFET → external load.

## Prototype

[![Completed prototype](docs/images/figure-3-prototype.png)](docs/images/figure-3-prototype.png)

The photograph and circuit diagram below are from the project report and show the assembled educational prototype.

[![Complete circuit diagram](docs/diagrams/figure-2-circuit-diagram.png)](docs/diagrams/figure-2-circuit-diagram.png)

## Components

| Component | Role |
|---|---|
| ESP32 DevKit | ADC sampling, I²C, GPIO control, state logic |
| Single-cell 3.7 V nominal LiPo | Battery under monitoring; approximately 4.2 V full |
| TP4056 module | Charging controller module; protection/load-sharing behavior must be verified for the exact board |
| MT3608 boost module | 5 V supply rail; measure output before connection |
| ACS712ELC-20A | Hall-effect load-current sensing |
| SSD1306 128×64 OLED | Battery, current, mode, and load-status display |
| Logic-level N-channel MOSFET | Low-side load switching |
| 3 LEDs and buzzer | ACTIVE/NORMAL/LOW POWER feedback |

## Pin assignments

| Signal | ESP32 pin | Connection / notes |
|---|---|---|
| OLED SDA | GPIO21 | I²C data |
| OLED SCL | GPIO22 | I²C clock |
| Battery divider midpoint | GPIO35 | ADC input |
| ACS712 output midpoint | GPIO34 | ADC input |
| MOSFET gate | GPIO26 | 100–220 Ω series resistor; 10 kΩ gate-to-source pull-down |
| ACTIVE LED | GPIO32 | Series current-limiting resistor |
| NORMAL LED | GPIO33 | Series current-limiting resistor |
| LOW-POWER LED | GPIO27 | Series current-limiting resistor |
| Buzzer | GPIO14 | Use a transistor driver if GPIO current is unsafe |

## Wiring

### Battery divider

- R1: 100 kΩ from battery positive to GPIO35 midpoint.
- R2: 100 kΩ from GPIO35 midpoint to common ground.
- Nominal reconstruction factor: **2.0**.
- Battery negative and ESP32 ground must share a reference.

### ACS712 signal divider

- R3: 10 kΩ series/top resistor from ACS712 OUT to GPIO34.
- R4: 20 kΩ from GPIO34 to ground.
- Nominal reconstruction factor: **1.5**.
- The ACS712 high-current terminals IP+ and IP− must carry the load current in series.

### MOSFET and load

- Low-side arrangement: load positive → supply, load negative → MOSFET drain, MOSFET source → common ground.
- Confirm the exact MOSFET pinout and datasheet.
- Use flyback protection for inductive loads.
- Verify LED resistors and buzzer drive capacity.

## Firmware behavior

The Arduino-framework implementation uses `analogReadMilliVolts()` to obtain ADC pin voltages and averages samples to reduce short-term noise. It initializes GPIO and I²C, calibrates the ACS712 at zero current, reads both sensors, updates the mode and load cutoff, then refreshes the OLED, LEDs, buzzer, and serial output.

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Normal: midpoint falls below 3.0 V
    Normal --> LowPower: midpoint falls to 1.5 V
    LowPower --> Normal: midpoint rises above 1.6 V
    Normal --> Active: midpoint rises to 3.0 V
```

The demonstration bands apply **at the measured/reconstructed battery voltage**:

| Battery voltage | Displayed state | Load policy |
|---|---|---|
| ≤ 1.5 V | LOW POWER | disabled by lockout |
| 1.6–2.9 V | NORMAL | disabled because voltage is below 3.0 V cutoff |
| ≥ 3.0 V | ACTIVE | enabled subject to duty control |
| 1.5–1.6 V or 2.9–3.0 V | previous state retained | remains subject to cutoff |

The independent cutoff is 3.0 V. One-second timing gives 100% on-time in ACTIVE, 60% in NORMAL, and 20% in LOW POWER. These are demonstration rules, not LiPo state-of-charge or safe-discharge limits.

## Calculations

**Battery voltage:**

`Vbattery = VGPIO35 × 2.0`

**ACS712 reconstructed output:**

`Vsensor = VGPIO34 × 1.5`

**ACS712 current:**

`I = (Vsensor - Vzero) / 0.100` amperes

For the nominal ACS712ELC-20A sensitivity of 100 mV/A. A 25 mV difference from zero represents an illustrative 0.25 A and is not a certified measurement. Always calibrate with zero current through the sensor and verify with a reference ammeter.

## Preliminary testing observations

| Test | Acceptance / reference | Observed result |
|---|---|---|
| MT3608 | 3.7 V input / 5.0 V output | 3.7 V input and 5.0 V output measured |
| OLED | stable display and correct I²C address | working |
| LEDs | assigned GPIO operation | working; one faulty LED replaced |
| MOSFET | ON/OFF switching, no excessive heating | ON/OFF switching successful |
| Battery divider | midpoint close to half battery voltage | corrected after an earlier wiring mismatch |
| ACS712 zero current | near 0 A after calibration | approximately 0.02 A |
| ACS712 loaded current | compare with reference ammeter | ACS712 approximately 0.25 A; reference approximately 0.26 A |
| Safety cutoff | MOSFET OFF below cutoff | MOSFET OFF below cutoff |

These observations require repeatability tests and calibrated reference measurements. A brief 0.25 A result can indicate actual load current or sensor/ADC offset.

## Build and software

- Framework: Arduino for ESP32
- Libraries: Adafruit GFX and Adafruit SSD1306
- Serial monitor: 115200 baud
- The actual project firmware was not present in the repository inspected for this README. `first.cpp` is only a generic C++ console example and is not ESP32 firmware.

Before uploading firmware:

1. Install the ESP32 board package in Arduino IDE.
2. Install Adafruit GFX and Adafruit SSD1306.
3. Configure the target ESP32 DevKit board.
4. Verify ADC pins and I²C address.
5. Add and upload the project firmware.

## Safety and limitations

- Do not intentionally discharge a LiPo to the 1.5 V demonstration threshold.
- Verify TP4056 protection/load-sharing behavior and MT3608 output before connection.
- Verify the exact MOSFET part, pinout, gate threshold, current rating, and thermal performance.
- ESP32 ADC readings vary by board and require multimeter calibration.
- The ACS712 offset and sensitivity require calibration against a reference meter.
- Use flyback protection for inductive loads and suitable LED resistors or drivers.
- Disconnect power before changing wiring; avoid short circuits and exposed battery terminals.

## Team

- Debargho Dutta
- Swaralipi Mukherjee
- Soham Khan
- Paridhi Khandelwal
- Jit Debnath

Roll numbers: 103, 104, 105, 112, 113 (not in a corresponding team listing order above).

## Future improvements

- Add hardware PWM for motors or fans
- Add averaging and validated overcurrent cutoff
- Implement hysteresis and low-pass filtering
- Use a battery fuel-gauge IC
- Add SD-card or wireless telemetry
- Add temperature sensing
- Use a suitable battery protection and power-path design
- Validate every mode with a current-limited bench supply

## License

See [LICENSE](LICENSE). The report and repository should retain the applicable institutional and personal contribution acknowledgements.`n