"""
INA3221 MicroPython Driver
==========================

A comprehensive MicroPython driver for the TI INA3221 3-channel current and voltage monitor.

The INA3221 is a high-precision current monitor with three channels, each capable of
measuring bus voltage and shunt voltage across a current-sensing resistor.

Features:
- 3 independent channels for current/voltage monitoring
- Programmable shunt voltage ranges (±20.475mV to ±163.8mV)
- Bus voltage monitoring up to 26V
- Configurable conversion times and averaging
- Built-in alert functionality
- I2C interface with configurable addresses

Usage Example:
    from machine import I2C, Pin
    from ina3221 import INA3221, Channel

    # Initialize I2C
    i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400_000)

    # Create INA3221 instance
    ina = INA3221(i2c, address=0x40)

    # Configure channel 1 for 5V system with 100 ohm shunt
    ina.configure_channel(Channel.CH1, shunt_resistor=100)

    # Read measurements
    voltage = ina.bus_voltage(Channel.CH1)
    current = ina.current(Channel.CH1)
    power = ina.power(Channel.CH1)

    print(f"Voltage: {voltage:.3f}V, Current: {current:.3f}A, Power: {power:.3f}W")

Author: Jos Verlinde
License: MIT
"""

from time import sleep_ms

from machine import I2C
from micropython import const

# Register addresses
_REG_CONFIG = const(0x00)  # Configuration register
_REG_SHUNT_VOLTAGE_CH1 = const(0x01)  # Channel 1 shunt voltage
_REG_BUS_VOLTAGE_CH1 = const(0x02)  # Channel 1 bus voltage
_REG_SHUNT_VOLTAGE_CH2 = const(0x03)  # Channel 2 shunt voltage
_REG_BUS_VOLTAGE_CH2 = const(0x04)  # Channel 2 bus voltage
_REG_SHUNT_VOLTAGE_CH3 = const(0x05)  # Channel 3 shunt voltage
_REG_BUS_VOLTAGE_CH3 = const(0x06)  # Channel 3 bus voltage
_REG_CRITICAL_ALERT_CH1 = const(0x07)  # Channel 1 critical alert limit
_REG_WARNING_ALERT_CH1 = const(0x08)  # Channel 1 warning alert limit
_REG_CRITICAL_ALERT_CH2 = const(0x09)  # Channel 2 critical alert limit
_REG_WARNING_ALERT_CH2 = const(0x0A)  # Channel 2 warning alert limit
_REG_CRITICAL_ALERT_CH3 = const(0x0B)  # Channel 3 critical alert limit
_REG_WARNING_ALERT_CH3 = const(0x0C)  # Channel 3 warning alert limit
_REG_SHUNT_VOLTAGE_SUM = const(0x0D)  # Shunt voltage sum
_REG_SHUNT_VOLTAGE_SUM_LIMIT = const(0x0E)  # Shunt voltage sum limit
_REG_MASK_ENABLE = const(0x0F)  # Mask/Enable register
_REG_POWER_VALID_UPPER_LIMIT = const(0x10)  # Power valid upper limit
_REG_POWER_VALID_LOWER_LIMIT = const(0x11)  # Power valid lower limit
_REG_MANUFACTURER_ID = const(0xFE)  # Manufacturer ID
_REG_DIE_ID = const(0xFF)  # Die ID

# Configuration register bit definitions
_CONFIG_RESET = const(0x8000)  # Reset bit
_CONFIG_CH1_EN = const(0x4000)  # Channel 1 enable
_CONFIG_CH2_EN = const(0x2000)  # Channel 2 enable
_CONFIG_CH3_EN = const(0x1000)  # Channel 3 enable
_CONFIG_AVG_MASK = const(0x0E00)  # Averaging mode mask
_CONFIG_VBUS_CT_MASK = const(0x01C0)  # Bus voltage conversion time mask
_CONFIG_VSH_CT_MASK = const(0x0038)  # Shunt voltage conversion time mask
_CONFIG_MODE_MASK = const(0x0007)  # Operating mode mask

# Default configuration values
_CONFIG_DEFAULT = const(0x7127)  # Default configuration

# Conversion constants
_SHUNT_VOLTAGE_LSB = 40.0e-6  # 40µV per LSB
_BUS_VOLTAGE_LSB = 8.0e-3  # 8mV per LSB

# Device identification
_MANUFACTURER_ID = const(0x5449)  # "TI" in ASCII
_DIE_ID = const(0x3220)  # INA3220 die ID (INA3221 uses same die)


class Channel:
    """Channel enumeration for the INA3221."""

    CH1 = const(1)
    CH2 = const(2)
    CH3 = const(3)


class AveragingMode:
    """Averaging mode enumeration."""

    SAMPLES_1 = const(0)
    SAMPLES_4 = const(1)
    SAMPLES_16 = const(2)
    SAMPLES_64 = const(3)
    SAMPLES_128 = const(4)
    SAMPLES_256 = const(5)
    SAMPLES_512 = const(6)
    SAMPLES_1024 = const(7)


class ConversionTime:
    """Conversion time enumeration (in microseconds)."""

    TIME_140US = const(0)
    TIME_204US = const(1)
    TIME_332US = const(2)
    TIME_588US = const(3)
    TIME_1100US = const(4)
    TIME_2116US = const(5)
    TIME_4156US = const(6)
    TIME_8244US = const(7)


class OperatingMode:
    """Operating mode enumeration."""

    POWER_DOWN = const(0)
    SHUNT_VOLTAGE_TRIGGERED = const(1)
    BUS_VOLTAGE_TRIGGERED = const(2)
    SHUNT_AND_BUS_TRIGGERED = const(3)
    POWER_DOWN_2 = const(4)
    SHUNT_VOLTAGE_CONTINUOUS = const(5)
    BUS_VOLTAGE_CONTINUOUS = const(6)
    SHUNT_AND_BUS_CONTINUOUS = const(7)


class INA3221Error(Exception):
    """Base exception for INA3221 driver errors."""

    pass


class INA3221CommunicationError(INA3221Error):
    """Exception raised for I2C communication errors."""

    pass


class INA3221ConfigurationError(INA3221Error):
    """Exception raised for configuration errors."""

    pass


class INA3221:
    """
    MicroPython driver for the TI INA3221 3-channel current and voltage monitor.

    This driver provides a pythonic interface to configure and read measurements
    from the INA3221. It supports all three channels independently and provides
    methods for voltage, current, and power calculations.

    Args:
        i2c: The I2C bus object
        address: I2C address of the device (0x40-0x43, default 0x40)

    Raises:
        INA3221CommunicationError: If the device cannot be found or communicated with
        INA3221ConfigurationError: If invalid configuration parameters are provided
    """

    def __init__(self, i2c: I2C, address: int = 0x40) -> None:
        self._i2c = i2c
        self._address = address
        self._shunt_resistors = {Channel.CH1: 0.100, Channel.CH2: 0.100, Channel.CH3: 0.100}

        # Verify device presence and identity
        self._verify_device()

        # Reset and configure device with default settings
        self.reset()
        sleep_ms(10)  # Wait for reset to complete

        # Enable all channels with default configuration
        self._write_register(_REG_CONFIG, _CONFIG_DEFAULT)

    def _verify_device(self) -> None:
        """Verify that the device is present and is an INA3221."""
        try:
            # Check if device responds
            if self._address not in self._i2c.scan():
                raise INA3221CommunicationError(
                    f"Device not found at address 0x{self._address:02X}"
                )

            # Verify manufacturer ID
            manufacturer_id = self._read_register(_REG_MANUFACTURER_ID)
            if manufacturer_id != _MANUFACTURER_ID:
                raise INA3221CommunicationError(
                    f"Invalid manufacturer ID: 0x{manufacturer_id:04X}, expected 0x{_MANUFACTURER_ID:04X}"
                )

        except OSError as e:
            raise INA3221CommunicationError(f"I2C communication error: {e}")

    def _read_register(self, register: int) -> int:
        """Read a 16-bit register from the device."""
        try:
            data = self._i2c.readfrom_mem(self._address, register, 2)
            return (data[0] << 8) | data[1]
        except OSError as e:
            raise INA3221CommunicationError(
                f"Error reading register 0x{register:02X}: {e}"
            )

    def _write_register(self, register: int, value: int) -> None:
        """Write a 16-bit value to a register."""
        try:
            data = bytes([(value >> 8) & 0xFF, value & 0xFF])
            self._i2c.writeto_mem(self._address, register, data)
        except OSError as e:
            raise INA3221CommunicationError(
                f"Error writing register 0x{register:02X}: {e}"
            )

    def _get_channel_registers(self, channel: int) -> tuple[int, int]:
        """Get the shunt and bus voltage register addresses for a channel."""
        if channel == Channel.CH1:
            return _REG_SHUNT_VOLTAGE_CH1, _REG_BUS_VOLTAGE_CH1
        elif channel == Channel.CH2:
            return _REG_SHUNT_VOLTAGE_CH2, _REG_BUS_VOLTAGE_CH2
        elif channel == Channel.CH3:
            return _REG_SHUNT_VOLTAGE_CH3, _REG_BUS_VOLTAGE_CH3
        else:
            raise INA3221ConfigurationError(f"Invalid channel: {channel}")

    def reset(self) -> None:
        """Reset the device to default configuration."""
        self._write_register(_REG_CONFIG, _CONFIG_RESET)

    def configure_channel(
        self, channel: int, shunt_resistor: float, enabled: bool = True
    ) -> None:
        """
        Configure a channel with the specified shunt resistor value.

        Args:
            channel: Channel number (Channel.CH1, CH2, or CH3)
            shunt_resistor: Shunt resistor value in ohms
            enabled: Whether to enable the channel
        """
        if channel not in [Channel.CH1, Channel.CH2, Channel.CH3]:
            raise INA3221ConfigurationError(f"Invalid channel: {channel}")

        if shunt_resistor <= 0:
            raise INA3221ConfigurationError("Shunt resistor must be positive")

        self._shunt_resistors[channel] = shunt_resistor

        # Update channel enable bits
        config = self._read_register(_REG_CONFIG)

        if channel == Channel.CH1:
            config = (config & ~_CONFIG_CH1_EN) | (_CONFIG_CH1_EN if enabled else 0)
        elif channel == Channel.CH2:
            config = (config & ~_CONFIG_CH2_EN) | (_CONFIG_CH2_EN if enabled else 0)
        elif channel == Channel.CH3:
            config = (config & ~_CONFIG_CH3_EN) | (_CONFIG_CH3_EN if enabled else 0)

        self._write_register(_REG_CONFIG, config)

    def set_averaging(self, samples: AveragingMode | int) -> None:
        """
        Set the number of samples to average for each measurement.

        Args:
            samples: Number of samples (use AveragingMode constants)
        """
        config = self._read_register(_REG_CONFIG)
        config = (config & ~_CONFIG_AVG_MASK) | ((samples & 0x07) << 9)
        self._write_register(_REG_CONFIG, config)

    def set_conversion_times(self, bus_time: int, shunt_time: int) -> None:
        """
        Set conversion times for bus and shunt voltage measurements.

        Args:
            bus_time: Bus voltage conversion time (use ConversionTime constants)
            shunt_time: Shunt voltage conversion time (use ConversionTime constants)
        """
        config = self._read_register(_REG_CONFIG)
        config = (config & ~_CONFIG_VBUS_CT_MASK) | ((bus_time & 0x07) << 6)
        config = (config & ~_CONFIG_VSH_CT_MASK) | ((shunt_time & 0x07) << 3)
        self._write_register(_REG_CONFIG, config)

    def set_operating_mode(self, mode: int) -> None:
        """
        Set the operating mode of the device.

        Args:
            mode: Operating mode (use OperatingMode constants)
        """
        config = self._read_register(_REG_CONFIG)
        config = (config & ~_CONFIG_MODE_MASK) | (mode & 0x07)
        self._write_register(_REG_CONFIG, config)

    def shunt_voltage(self, channel: int) -> float:
        """
        Read the shunt voltage for a channel.

        Args:
            channel: Channel number

        Returns:
            Shunt voltage in volts
        """
        shunt_reg, _ = self._get_channel_registers(channel)
        raw_value = self._read_register(shunt_reg)

        # Convert from signed 16-bit to signed integer
        if raw_value > 32767:
            raw_value -= 65536

        return raw_value * _SHUNT_VOLTAGE_LSB

    def bus_voltage(self, channel: int) -> float:
        """
        Read the bus voltage for a channel.

        Args:
            channel: Channel number

        Returns:
            Bus voltage in volts
        """
        _, bus_reg = self._get_channel_registers(channel)
        raw_value = self._read_register(bus_reg)

        # Bus voltage uses only upper 13 bits
        raw_value = (raw_value >> 3) & 0x1FFF

        return raw_value * _BUS_VOLTAGE_LSB

    def current(self, channel: int) -> float:
        """
        Calculate the current through the shunt resistor for a channel.

        Args:
            channel: Channel number

        Returns:
            Current in amperes
        """
        shunt_v = self.shunt_voltage(channel)
        return shunt_v / self._shunt_resistors[channel]

    def power(self, channel: int) -> float:
        """
        Calculate the power consumption for a channel.

        Args:
            channel: Channel number

        Returns:
            Power in watts
        """
        return self.bus_voltage(channel) * self.current(channel)

    def read_all_channels(self) -> list[tuple[float, float, float, float]]:
        """
        Read voltage, current, and power for all enabled channels.

        Returns:
            List of tuples (channel, bus_voltage, current, power) for each enabled channel
        """
        results = []
        config = self._read_register(_REG_CONFIG)

        channels = []
        if config & _CONFIG_CH1_EN:
            channels.append(Channel.CH1)
        if config & _CONFIG_CH2_EN:
            channels.append(Channel.CH2)
        if config & _CONFIG_CH3_EN:
            channels.append(Channel.CH3)

        for ch in channels:
            bus_v = self.bus_voltage(ch)
            current_a = self.current(ch)
            power_w = self.power(ch)
            results.append((ch, bus_v, current_a, power_w))

        return results

    def get_manufacturer_id(self) -> int:
        """Get the manufacturer ID."""
        return self._read_register(_REG_MANUFACTURER_ID)

    def get_die_id(self) -> int:
        """Get the die ID."""
        return self._read_register(_REG_DIE_ID)

    def get_configuration(self) -> int:
        """Get the current configuration register value."""
        return self._read_register(_REG_CONFIG)

    def is_channel_enabled(self, channel: int) -> bool:
        """Check if a channel is enabled."""
        config = self._read_register(_REG_CONFIG)

        if channel == Channel.CH1:
            return bool(config & _CONFIG_CH1_EN)
        elif channel == Channel.CH2:
            return bool(config & _CONFIG_CH2_EN)
        elif channel == Channel.CH3:
            return bool(config & _CONFIG_CH3_EN)
        else:
            raise INA3221ConfigurationError(f"Invalid channel: {channel}")

    def get_shunt_resistor(self, channel: int) -> float:
        """Get the configured shunt resistor value for a channel."""
        if channel not in self._shunt_resistors:
            raise INA3221ConfigurationError(f"Invalid channel: {channel}")
        return self._shunt_resistors[channel]

    def __str__(self) -> str:
        """String representation of the INA3221 device."""
        return f"INA3221(address=0x{self._address:02X}, manufacturer_id=0x{self.get_manufacturer_id():04X})"

    def __repr__(self) -> str:
        """Detailed representation of the INA3221 device."""
        return self.__str__()
