"""
INA3221 Usage Example and Data Logging Demo
===========================================

This example demonstrates how to use the INA3221 driver to monitor current
and voltage for multiple devices. It's designed for typical use cases where
you need to monitor 1-2 devices in the 3-6V range.

The example shows:
1. Basic setup and configuration
2. Single channel monitoring
3. Multi-channel data logging
4. Power calculation and efficiency monitoring
5. Continuous monitoring with data output

Hardware setup:
- Connect INA3221 to I2C bus (SCL=Pin 22, SDA=Pin 21 on ESP32)
- Channel 1: Monitor main system power (5V rail)
- Channel 2: Monitor sensor/peripheral power (3.3V rail)
- Channel 3: Optional - additional device monitoring

Shunt resistor recommendations:
- For currents up to 1A: 0.1 Ohm (common choice)
- For currents up to 3A: 0.05 Ohm or 0.033 Ohm
- For low current (< 100mA): 1 Ohm

"""

import gc
import time

from machine import I2C, Pin

from ina3221 import INA3221, AveragingMode, Channel, ConversionTime, OperatingMode


def setup_ina3221() -> INA3221:
    """Initialize and configure the INA3221 device."""
    print("Initializing INA3221 Power Monitor...")

    # Initialize I2C bus
    # Adjust pins according to your board (ESP32 example)
    i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)

    # Scan for I2C devices
    devices = i2c.scan()
    print(f"I2C devices found: {[hex(addr) for addr in devices]}")

    try:
        # Create INA3221 instance (default address 0x40)
        ina = INA3221(i2c, address=0x40)

        print(f"Device found: {ina}")
        print(f"Manufacturer ID: 0x{ina.get_manufacturer_id():04X}")
        print(f"Die ID: 0x{ina.get_die_id():04X}")

        return ina

    except Exception as e:
        print(f"Error initializing INA3221: {e}")
        raise


def configure_channels(ina: INA3221) -> None:
    """Configure channels for typical monitoring scenarios."""
    print("\nConfiguring channels...")

    # Channel 1: Main system power (5V rail with 0.1 Ohm shunt)
    # Typical for monitoring main board current consumption
    ina.configure_channel(Channel.CH1, shunt_resistor=0.1, enabled=True)
    print("Channel 1: Main system power (5V, 0.1 Ohm shunt)")

    # Channel 2: Sensor/peripheral power (3.3V rail with 0.1 Ohm shunt)
    # For monitoring sensors, WiFi modules, etc.
    ina.configure_channel(Channel.CH2, shunt_resistor=0.1, enabled=True)
    print("Channel 2: Peripheral power (3.3V, 0.1 Ohm shunt)")

    # Channel 3: Optional additional monitoring (disabled by default)
    ina.configure_channel(Channel.CH3, shunt_resistor=0.1, enabled=False)
    print("Channel 3: Disabled")

    # Configure for better accuracy with averaging
    ina.set_averaging(AveragingMode.SAMPLES_16)  # Average 16 samples

    # Set faster conversion times for responsive monitoring
    ina.set_conversion_times(ConversionTime.TIME_1100US, ConversionTime.TIME_1100US)

    # Continuous monitoring mode
    ina.set_operating_mode(OperatingMode.SHUNT_AND_BUS_CONTINUOUS)

    print("Configuration complete!")


def read_single_measurement(ina: INA3221, channel: int) -> dict | None:
    """Read and return measurements for a single channel."""
    try:
        bus_voltage = ina.bus_voltage(channel)
        shunt_voltage = ina.shunt_voltage(channel)
        current = ina.current(channel)
        power = ina.power(channel)

        return {
            "channel": channel,
            "bus_voltage": bus_voltage,
            "shunt_voltage": shunt_voltage,
            "current": current,
            "power": power,
            "shunt_resistor": ina.get_shunt_resistor(channel),
        }
    except Exception as e:
        print(f"Error reading channel {channel}: {e}")
        return None


def print_measurement(data: dict | None) -> None:
    """Print measurement data in a formatted way."""
    if data is None:
        return

    ch = data["channel"]
    print(f"Channel {ch}:")
    print(f"  Bus Voltage:   {data['bus_voltage']:7.3f} V")
    print(f"  Shunt Voltage: {data['shunt_voltage'] * 1000:7.3f} mV")
    print(f"  Current:       {data['current'] * 1000:7.3f} mA")
    print(f"  Power:         {data['power'] * 1000:7.3f} mW")
    print(f"  Shunt R:       {data['shunt_resistor']:7.3f}  Ohm")


def basic_monitoring_example(ina: INA3221) -> None:
    """Basic example - read and display measurements."""
    print("\n" + "=" * 50)
    print("Basic Monitoring Example")
    print("=" * 50)

    for i in range(5):
        print(f"\nReading {i + 1}/5:")

        # Read Channel 1 (main system)
        ch1_data = read_single_measurement(ina, Channel.CH1)
        if ch1_data:
            print_measurement(ch1_data)

        # Read Channel 2 (peripherals) if enabled
        if ina.is_channel_enabled(Channel.CH2):
            ch2_data = read_single_measurement(ina, Channel.CH2)
            if ch2_data:
                print()
                print_measurement(ch2_data)

        time.sleep(2)


def continuous_logging_example(ina: INA3221, duration_seconds: int = 30) -> None:
    """Continuous monitoring with CSV-style logging."""
    print("\n" + "=" * 50)
    print(f"Continuous Logging Example ({duration_seconds}s)")
    print("=" * 50)

    # Print CSV header
    print("Time(s),CH1_V(V),CH1_I(mA),CH1_P(mW),CH2_V(V),CH2_I(mA),CH2_P(mW)")

    start_time = time.time()

    try:
        while (time.time() - start_time) < duration_seconds:
            current_time = time.time() - start_time

            # Read all enabled channels
            measurements = ina.read_all_channels()

            # Create data row
            row_data: dict[str, float] = {"time": current_time}

            for ch, bus_v, current_a, power_w in measurements:
                row_data[f"ch{ch}_v"] = bus_v
                row_data[f"ch{ch}_i"] = current_a * 1000  # Convert to mA
                row_data[f"ch{ch}_p"] = power_w * 1000  # Convert to mW

            # Print CSV row
            print(
                f"{row_data['time']:6.1f},"
                f"{row_data.get('ch1_v', 0):6.3f},"
                f"{row_data.get('ch1_i', 0):7.1f},"
                f"{row_data.get('ch1_p', 0):7.1f},"
                f"{row_data.get('ch2_v', 0):6.3f},"
                f"{row_data.get('ch2_i', 0):7.1f},"
                f"{row_data.get('ch2_p', 0):7.1f}"
            )

            time.sleep(1)  # 1 second intervals

    except KeyboardInterrupt:
        print("\nLogging stopped by user")


def power_efficiency_example(ina: INA3221) -> None:
    """Example showing power efficiency calculations."""
    print("\n" + "=" * 50)
    print("Power Efficiency Analysis")
    print("=" * 50)

    for i in range(3):
        print(f"\nMeasurement {i + 1}/3:")

        # Read both channels
        ch1_data = read_single_measurement(ina, Channel.CH1)
        ch2_data = read_single_measurement(ina, Channel.CH2)

        if ch1_data and ch2_data and ina.is_channel_enabled(Channel.CH2):
            # Calculate efficiency (peripheral power / total power)
            total_power = ch1_data["power"] + ch2_data["power"]
            if total_power > 0:
                peripheral_efficiency = (ch2_data["power"] / total_power) * 100
            else:
                peripheral_efficiency = 0

            print(f"Main System:     {ch1_data['power'] * 1000:6.1f} mW")
            print(f"Peripherals:     {ch2_data['power'] * 1000:6.1f} mW")
            print(f"Total Power:     {total_power * 1000:6.1f} mW")
            print(f"Peripheral %:    {peripheral_efficiency:6.1f}%")

            # Power quality indicators
            if ch1_data["current"] > 0:
                voltage_regulation = (ch1_data["bus_voltage"] / 5.0) * 100
                print(f"5V Rail Quality: {voltage_regulation:6.1f}%")

        time.sleep(3)


def error_handling_example(ina: INA3221) -> None:
    """Demonstrate error handling and recovery."""
    print("\n" + "=" * 50)
    print("Error Handling Example")
    print("=" * 50)

    try:
        # Try to read from a disabled channel
        if not ina.is_channel_enabled(Channel.CH3):
            print("Reading from disabled Channel 3...")
            ch3_data = read_single_measurement(ina, Channel.CH3)
            if ch3_data:
                print("Unexpectedly got data from disabled channel")

        # Test invalid configuration
        print("Testing invalid shunt resistor...")
        try:
            ina.configure_channel(Channel.CH1, shunt_resistor=-0.1)
        except Exception as e:
            print(f"Caught expected error: {e}")

        print("Error handling test complete")

    except Exception as e:
        print(f"Unexpected error: {e}")


def main() -> None:
    """Main function demonstrating INA3221 usage."""
    print("INA3221 MicroPython Driver Demo")
    print("Version 1.0")
    print("=" * 50)

    try:
        # Initialize the device
        ina = setup_ina3221()

        # Configure channels for typical use case
        configure_channels(ina)

        # Wait for initial settling
        print("\nWaiting for measurements to settle...")
        time.sleep(2)

        # Run examples
        basic_monitoring_example(ina)
        continuous_logging_example(ina, duration_seconds=15)
        power_efficiency_example(ina)
        error_handling_example(ina)

        print("\n" + "=" * 50)
        print("Demo completed successfully!")
        print("For continuous monitoring, call continuous_logging_example()")
        print("with your desired duration.")

    except KeyboardInterrupt:
        print("\nDemo interrupted by user")
    except Exception as e:
        print(f"\nDemo failed with error: {e}")
        print("Check your hardware connections and I2C configuration")
    finally:
        print("\nCleaning up...")
        gc.collect()


# Simple usage for quick testing
def quick_test() -> None:
    """Quick test function for basic functionality."""
    try:
        i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)
        ina = INA3221(i2c)

        # Simple configuration
        ina.configure_channel(Channel.CH1, shunt_resistor=0.1)

        # Single reading
        voltage = ina.bus_voltage(Channel.CH1)
        current = ina.current(Channel.CH1)
        power = ina.power(Channel.CH1)

        print("Quick Test Results:")
        print(f"Voltage: {voltage:.3f}V")
        print(f"Current: {current * 1000:.1f}mA")
        print(f"Power: {power * 1000:.1f}mW")

    except Exception as e:
        print(f"Quick test failed: {e}")


if __name__ == "__main__":
    main()
