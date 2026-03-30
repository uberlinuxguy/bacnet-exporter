"""Simple test BACnet device for testing the exporter."""

import logging
from bacpypes.local.device import LocalDeviceObject
from bacpypes.app import BIPSimpleApplication
from bacpypes.object import AnalogInputObject, BinaryInputObject, AnalogValueObject

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_test_device():
    """Create a simple test BACnet device with some objects."""

    # Create local device object
    device_object = LocalDeviceObject(
        objectName="test-device",
        objectIdentifier=12345,
        vendorName="Test Vendor",
        vendorIdentifier=1234,
        firmwareRevision="1.0.0",
        applicationSoftwareRevision="1.0.0",
        modelName="Test BACnet Device",
        systemStatus="active",
        maxAPDULengthAccepted=1476,
        segmentationSupported="both",
        vendorStationName="test-device",
        protocolVersion=14,
        protocolRevision=14,
    )

    # Create some test objects
    temperature_sensor = AnalogInputObject(
        objectName="analog-input-0",
        objectIdentifier=0,
        presentValue=22.5,
        statusFlags=[],
        reliability="no-fault",
        description="Temperature Sensor",
        engineerUnits="degC",
    )

    humidity_sensor = AnalogInputObject(
        objectName="analog-input-1",
        objectIdentifier=1,
        presentValue=45.0,
        statusFlags=[],
        reliability="no-fault",
        description="Humidity Sensor",
        engineerUnits="percent",
    )

    door_sensor = BinaryInputObject(
        objectName="binary-input-0",
        objectIdentifier=0,
        presentValue=0,  # inactive/closed
        statusFlags=[],
        reliability="no-fault",
        description="Door Contact",
    )

    # Create BACnet/IP application
    app = BIPSimpleApplication(
        localDevice=device_object,
        localAddress="0.0.0.0:47808",
    )

    # Register objects with the device
    device_object.add_object(temperature_sensor)
    device_object.add_object(humidity_sensor)
    device_object.add_object(door_sensor)

    logger.info(f"Test device created with ID {device_object.objectIdentifier}")
    logger.info(f"  - Temperature Sensor: {temperature_sensor.presentValue}°C")
    logger.info(f"  - Humidity Sensor: {humidity_sensor.presentValue}%")
    logger.info(f"  - Door Sensor: {door_sensor.presentValue} (closed)")

    return app, device_object


def run_test_device():
    """Run the test device."""
    import time

    app, device_object = create_test_device()

    logger.info("Test device started. Press Ctrl+C to stop.")

    try:
        while True:
            # Simulate some value changes
            current_time = time.time()
            hour = int(current_time % 3600) / 3600 * 24

            # Temperature varies slightly
            device_object.get_object(0).presentValue = 22.5 + (hour % 2) * 0.5
            device_object.get_object(1).presentValue = 45.0 + (hour % 2) * 2.0

            time.sleep(1)

    except KeyboardInterrupt:
        logger.info("Test device stopped.")


if __name__ == "__main__":
    run_test_device()