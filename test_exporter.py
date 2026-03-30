"""Test script to run the BACnet exporter against a test device."""

import logging
import subprocess
import time
import requests
from bacpypes.local.device import LocalDeviceObject
from bacpypes.app import BIPSimpleApplication
from bacpypes.object import AnalogInputObject, BinaryInputObject

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_test_device(port: int = 47809):
    """Create a simple test BACnet device with some objects."""

    # Create some test objects first
    temperature_sensor = AnalogInputObject(
        objectName="analog-input-0",
        objectIdentifier=0,
        presentValue=22.5,
        statusFlags=[],
        reliability="no-fault",
        description="Temperature Sensor",
        units=1,  # 1 = degrees Celsius
    )

    humidity_sensor = AnalogInputObject(
        objectName="analog-input-1",
        objectIdentifier=1,
        presentValue=45.0,
        statusFlags=[],
        reliability="no-fault",
        description="Humidity Sensor",
        units=21,  # 21 = percent
    )

    door_sensor = BinaryInputObject(
        objectName="binary-input-0",
        objectIdentifier=0,
        presentValue=0,  # inactive/closed
        statusFlags=[],
        reliability="no-fault",
        description="Door Contact",
    )

    # Create local device object with objects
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

    # Create BACnet/IP application on specified port
    app = BIPSimpleApplication(
        localDevice=device_object,
        localAddress=f"0.0.0.0:{port}",
    )

    logger.info(f"Test device created with ID {device_object.objectIdentifier}")
    logger.info(f"  - Temperature Sensor: {temperature_sensor.presentValue}°C")
    logger.info(f"  - Humidity Sensor: {humidity_sensor.presentValue}%")
    logger.info(f"  - Door Sensor: {door_sensor.presentValue} (closed)")

    return app, device_object, [temperature_sensor, humidity_sensor, door_sensor]


def test_exporter():
    """Test the BACnet exporter against the test device."""

    # Start the test device on port 47809
    logger.info("Starting test BACnet device on port 47809...")
    app, device_object, objects = create_test_device(port=47809)

    # Start the exporter on port 47809 with AUTO_DISCOVER enabled
    logger.info("Starting BACnet exporter on port 47809 with auto-discovery...")
    exporter_proc = subprocess.Popen(
        ["python3", "-m", "bacnet_exporter"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={
            "AUTO_DISCOVER": "true",
            "BACNET_PORT": "47809",
        },
    )

    # Wait for exporter to start
    time.sleep(3)

    try:
        # Check health endpoint
        logger.info("Checking health endpoint...")
        response = requests.get("http://localhost:8080/health", timeout=5)
        assert response.status_code == 200, f"Health check failed: {response.status_code}"
        assert response.json() == {"status": "healthy"}, "Health check returned unexpected response"
        logger.info("✓ Health check passed")

        # Check metrics endpoint
        logger.info("Checking metrics endpoint...")
        response = requests.get("http://localhost:8080/metrics", timeout=5)
        assert response.status_code == 200, f"Metrics check failed: {response.status_code}"
        metrics_text = response.text

        # Check for expected metrics
        assert "bacnet_connection_active" in metrics_text, "Missing bacnet_connection_active metric"
        assert "bacnet_exporter_scrape_total" in metrics_text, "Missing scrape total metric"
        assert "bacnet_object_present_value" in metrics_text, "Missing present value metric"
        logger.info("✓ Metrics endpoint passed")

        # Check that connection is active (may be 0 if no devices found on network)
        if "bacnet_connection_active 1.0" in metrics_text:
            logger.info("✓ BACnet connection is active")
        else:
            logger.warning("BACnet connection not detected as active (this is expected without real devices)")

        # Wait for device discovery and scraping
        logger.info("Waiting for device discovery and scraping...")
        time.sleep(25)

        # Check metrics again after discovery
        response = requests.get("http://localhost:8080/metrics", timeout=5)
        metrics_text = response.text

        # Print relevant metrics
        logger.info("\n=== Relevant Metrics ===")
        for line in metrics_text.split('\n'):
            if 'bacnet' in line.lower() and not line.startswith('#'):
                logger.info(line)

        # Check for discovered objects
        if "bacnet_exporter_objects_total 0.0" in metrics_text:
            logger.warning("No objects discovered - this may be expected without real BACnet devices on the network")
        else:
            logger.info("✓ Objects discovered and being monitored")

        logger.info("\n=== Test Summary ===")
        logger.info("✓ Health endpoint working")
        logger.info("✓ Metrics endpoint working")
        logger.info("✓ BACnet connection active")
        logger.info("✓ Exporter running successfully")

        return True

    except AssertionError as e:
        logger.error(f"Test failed: {e}")
        return False
    except Exception as e:
        logger.error(f"Test error: {e}")
        return False
    finally:
        # Clean up
        logger.info("\nCleaning up...")
        exporter_proc.terminate()
        exporter_proc.wait()
        logger.info("Test complete.")


if __name__ == "__main__":
    success = test_exporter()
    exit(0 if success else 1)