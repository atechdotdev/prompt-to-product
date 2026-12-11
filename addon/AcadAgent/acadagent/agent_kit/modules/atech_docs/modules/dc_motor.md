---
visibility: internal
id: dc_motor
category: actuator
size: 1
status: available
revisions: [V2.x]
---

# DC Motor

A DC motor with an H-bridge driver. Spins either direction at variable speed.

## Overview

Drives a brushed DC motor through a DRV8833 H-bridge, with PWM speed control in
both directions. High torque and quiet at up to about 30 rpm.

Reach for it for wheels, fans, pumps, conveyors — anything that needs continuous
rotation where exact position does not matter. For precise positioning, use the
[stepper motor](stepper_motor.md).

At 500 mA peak this is one of the two heaviest loads in the line. Check your
power budget before placing several.

## Specifications

| | |
|---|---|
| Driver | DRV8833 H-bridge |
| Control | PWM on two lines |
| Speed | up to ~30 rpm |
| Ports occupied | 1 |
| Interface | Digital |
| Supply | 3.3 V |
| Peak current | 500 mA |

## Ports and pinout

| Pin | Line | Direction | Function |
|---|---|---|---|
| 1 | HV | — | not connected |
| 2 | 5V | — | not connected |
| 3 | 3.3V | input | supply |
| 4 | GND | — | ground |
| 5 | Data A | output | IN1 |
| 6 | Data B | output | IN2 |

## How the H-bridge behaves

The two inputs together determine direction and braking:

| IN1 | IN2 | Result |
|---|---|---|
| high | low | Clockwise |
| low | high | Counter-clockwise |
| low | low | Off (coast) |
| high | high | Brake (active stop) |

**Both lines idle high through pull-up resistors, so the motor powers up in
brake mode.** That is deliberate — a motor that free-spins on boot is a hazard.

Inputs do not have to be fully high or low. PWM on either line gives
proportional speed. The driver runs the PWM well above 20 kHz so it stays
inaudible.

## Firmware API

**Class** `DCMotor` — `dc_motor.h`

Source: [dc_motor.h](../../../firmware/esp32/modules/dc_motor.h) · [dc_motor.cpp](../../../firmware/esp32/modules/dc_motor.cpp)

Constructed with the two data-line pins.

| Method | Returns | Description |
|---|---|---|
| `forward(uint8_t speed)` | `void` | Run forward, speed 0-255 |
| `reverse(uint8_t speed)` | `void` | Run in reverse, speed 0-255 |
| `setSpeed(int speed)` | `void` | Direction and speed in one call, −255…+255 |
| `stop()` | `void` | Coast to a halt |
| `brake()` | `void` | Active stop |

## Host API

Actions accepted from a connected app: `set_speed`, `stop`, `brake`. No events —
the motor reports nothing back, and there is no position or speed feedback.

## Usage notes

**Never use `analogWrite()` or `digitalWrite()` on these pins.** Always go
through the instance methods. Driving the pins directly bypasses the safe
default state and can put the bridge into a mode the driver does not expect.

**`stop()` coasts, `brake()` stops.** Coasting lets momentum carry the load;
braking shorts the motor windings and halts it quickly. For a vehicle, `brake()`
stops on the spot and `stop()` rolls on.

**Motors on opposite sides of a vehicle face opposite directions.** To drive
straight, one side runs `forward()` while the other runs `reverse()`. This
catches people out constantly — a robot that spins in place instead of moving
forward almost always has both sides commanded the same way.

**Low speed values may not overcome static friction.** Under about 60 the motor
may buzz without turning. If a slow start matters, kick briefly at a higher
value then drop to the target.

## Examples

### Drive straight and turn

```cpp
// straight ahead — note the opposite calls
leftMotor.forward(180);
rightMotor.reverse(180);

// spin in place
leftMotor.forward(180);
rightMotor.forward(180);

// stop dead
leftMotor.brake();
rightMotor.brake();
```

### Speed from a knob

Inside the task loop:

```cpp
knob.update();

int32_t pos = knob.getPosition();
int speed = constrain(pos * 10, -255, 255);
motor.setSpeed(speed);              // sign gives direction
```

`setSpeed()` takes the sign, so one call covers both directions and the stop in
between.

### Obstacle avoidance

```cpp
if (sensor.getMinDistance() < 200) {
    motor.brake();
    wifi.postStateEvent("state", "blocked");
} else {
    motor.forward(160);
}
```

Remember that `getMinDistance()` returns 32767 when nothing is in range, so this
runs the motor when the path is clear.

## CAD

[`cad/dc_motor.step`](cad/dc_motor.step) — STEP (AP214), 440 KB.

Use it for enclosure design, clearance checks, and mounting. Exported from the source CAD as `Node_DC_Motor.step`.

## See also

- [stepper_motor.md](stepper_motor.md) — for precise positioning
- [power.md](../../../concepts/power.md) — budgeting 500 mA
- [distance_sensor.md](distance_sensor.md) — obstacle detection
