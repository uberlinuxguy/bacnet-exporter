"""BACnet client module for connecting to BACnet devices and reading properties."""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from bacpypes.apdu import WhoIsRequest, IAmRequest, ReadPropertyRequest, ReadPropertyMultipleRequest
from bacpypes.local.device import LocalDeviceObject
from bacpypes.object import ObjectPropertyReference, PropertyIdentifier
from bacpypes.app import BIPSimpleApplication

logger = logging.getLogger(__name__)


class BACnetClient:
    """Client for connecting to BACnet devices and reading properties."""

    def __init__(
        self,
        device_ip: str = "255.255.255.255",
        device_port: int = 47808,
        local_device_ip: Optional[str] = None,
        timeout: float = 5.0,
    ):
        """
        Initialize the BACnet client.

        Args:
            device_ip: IP address of the BACnet device (or broadcast address)
            device_port: BACnet port (default 47808 for BACnet/IP)
            local_device_ip: Local device IP address (optional)
            timeout: Timeout for BACnet operations in seconds
        """
        self.device_ip = device_ip
        self.device_port = device_port
        self.local_device_ip = local_device_ip
        self.timeout = timeout
        self.app: Optional[BIPSimpleApplication] = None
        self.device_object: Optional[LocalDeviceObject] = None
        self._device_objects: Dict[int, Dict[str, Any]] = {}

    def _create_device_object(self) -> LocalDeviceObject:
        """Create and configure the local device object."""
        return LocalDeviceObject(
            objectName="bacnet-exporter",
            objectIdentifier=8192,
            vendorName="BACnet Exporter",
            vendorIdentifier=9999,
            firmwareRevision="1.0.0",
            applicationSoftwareRevision="1.0.0",
            modelName="BACnet Prometheus Exporter",
            systemStatus="active",
            maxAPDULengthAccepted=1476,
            segmentationSupported="both",
            vendorStationName="bacnet-exporter",
            protocolVersion=14,
            protocolRevision=14,
        )

    def connect(self) -> bool:
        """
        Connect to the BACnet network.

        Returns:
            True if connection was successful
        """
        try:
            # Create local device object
            self.device_object = self._create_device_object()

            # Create BACnet/IP application
            self.app = BIPSimpleApplication(
                localDevice=self.device_object,
                localAddress=f"{self.device_ip}:{self.device_port}",
            )

            logger.info(f"Connected to BACnet network at {self.device_ip}:{self.device_port}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to BACnet network: {e}")
            return False

    def discover_devices(self) -> List[Dict[str, Any]]:
        """
        Discover BACnet devices on the network.

        Returns:
            List of discovered devices with their properties
        """
        if not self.app:
            logger.warning("Application not initialized. Call connect() first.")
            return []

        devices = []
        try:
            # Send Who-Is request
            self.app.who_is()

            # Wait for I-Am responses
            time.sleep(2)

            # Get discovered devices from the app's device info cache
            if hasattr(self.app, 'device_info_cache'):
                for device_id, info in self.app.device_info_cache.items():
                    devices.append({
                        'device_id': device_id,
                        'object_identifier': getattr(info, 'objectIdentifier', device_id),
                        'object_name': getattr(info, 'objectName', ''),
                        'vendor_name': getattr(info, 'vendorName', ''),
                        'model_name': getattr(info, 'modelName', ''),
                    })

        except Exception as e:
            logger.error(f"Error discovering devices: {e}")

        return devices

    def discover_objects(self, device_id: int) -> List[Dict[str, Any]]:
        """
        Discover all objects on a BACnet device by reading object-list property.

        Args:
            device_id: BACnet device ID

        Returns:
            List of discovered objects with their properties
        """
        if not self.app:
            logger.warning("Application not initialized. Call connect() first.")
            return []

        objects = []
        try:
            # Read the object-list property from the device object
            object_reference = ObjectPropertyReference(
                objectType='device',
                objectInstance=0,
                propertyIdentifier='object-list',
            )

            response = self.app.read_property(
                destination=f"{device_id}",
                objectReference=object_reference,
            )

            if response:
                # The response contains a list of object identifiers
                # Each identifier is a tuple like ('analog-input', 0)
                if isinstance(response, (list, tuple)):
                    for obj_id in response:
                        if isinstance(obj_id, (list, tuple)) and len(obj_id) >= 2:
                            obj_type = str(obj_id[0])
                            obj_instance = obj_id[1] if isinstance(obj_id[1], int) else 0
                            objects.append({
                                'object_type': obj_type,
                                'object_instance': obj_instance,
                                'object_identifier': (obj_type, obj_instance),
                            })
                            logger.debug(f"Found object: {obj_type}:{obj_instance}")

        except Exception as e:
            logger.error(f"Error discovering objects on device {device_id}: {e}")

        return objects

    def discover_points(
        self,
        device_id: int,
        properties: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Discover all points (objects with values) on a BACnet device.

        Args:
            device_id: BACnet device ID
            properties: List of properties to read (defaults to present-value)

        Returns:
            List of discovered points with their values
        """
        if properties is None:
            properties = ['present-value', 'reliability', 'status-flags', 'object-name', 'description', 'units']

        points = []
        try:
            # First discover all objects
            objects = self.discover_objects(device_id)

            # Filter to only objects that might have values
            value_object_types = {
                'analog-input', 'analog-output', 'analog-value',
                'binary-input', 'binary-output', 'binary-value',
                'multi-state-input', 'multi-state-output', 'multi-state-value',
            }

            for obj in objects:
                if obj['object_type'] in value_object_types:
                    # Read the properties for this object
                    result = self.read_multiple_properties(
                        device_id=device_id,
                        object_type=obj['object_type'],
                        object_instance=obj['object_instance'],
                        property_ids=properties,
                    )

                    if result:
                        points.append({
                            'device_id': device_id,
                            'object_type': obj['object_type'],
                            'object_instance': obj['object_instance'],
                            'properties': result,
                        })

        except Exception as e:
            logger.error(f"Error discovering points on device {device_id}: {e}")

        return points

    def read_property(
        self,
        device_id: int,
        object_type: str,
        object_instance: int,
        property_id: str,
    ) -> Optional[Any]:
        """
        Read a single property from a BACnet object.

        Args:
            device_id: BACnet device ID
            object_type: BACnet object type (e.g., 'analog-input')
            object_instance: Object instance number
            property_id: Property ID to read (e.g., 'present-value')

        Returns:
            Property value or None if read failed
        """
        if not self.app:
            return None

        try:
            # Create object reference
            object_reference = ObjectPropertyReference(
                objectType=object_type,
                objectInstance=object_instance,
                propertyIdentifier=property_id,
            )

            # Send read property request
            response = self.app.read_property(
                destination=f"{device_id}",
                objectReference=object_reference,
            )

            if response:
                return response

        except Exception as e:
            logger.error(f"Error reading property {property_id} from {object_type}:{object_instance}: {e}")

        return None

    def read_multiple_properties(
        self,
        device_id: int,
        object_type: str,
        object_instance: int,
        property_ids: List[str],
    ) -> Dict[str, Any]:
        """
        Read multiple properties from a BACnet object.

        Args:
            device_id: BACnet device ID
            object_type: BACnet object type
            object_instance: Object instance number
            property_ids: List of property IDs to read

        Returns:
            Dictionary mapping property IDs to their values
        """
        results = {}

        for property_id in property_ids:
            value = self.read_property(device_id, object_type, object_instance, property_id)
            results[property_id] = value

        return results

    def read_object(
        self,
        device_id: int,
        object_type: str,
        object_instance: int,
    ) -> Optional[Dict[str, Any]]:
        """
        Read all properties from a BACnet object.

        Args:
            device_id: BACnet device ID
            object_type: BACnet object type
            object_instance: Object instance number

        Returns:
            Dictionary of all properties or None if read failed
        """
        # Common BACnet properties to read
        common_properties = [
            'object-name',
            'object-type',
            'object-instance',
            'description',
            'present-value',
            'status-flags',
            'engineer-units',
            'units',
            'description-of-units',
            'out-of-service',
            'event-state',
            'reliability',
            'time-sync-received',
            'phase',
            'phase-1',
            'phase-2',
            'phase-3',
            'frequency',
            'voltage',
            'current',
            'power',
            'power-factor',
            'apparent-power',
            'active-power',
            'reactive-power',
            'total-power',
            'setpoint',
            'priority-array',
            'event-enable',
            'deadband',
            'event-threshold',
            'notification-class',
            'event-time-delays',
            'out-of-service',
            'status-flag',
            'event-type',
            'time-sync-received',
        ]

        return self.read_multiple_properties(device_id, object_type, object_instance, common_properties)

    def close(self):
        """Close the BACnet connection."""
        if self.app:
            self.app = None
        if self.device_object:
            self.device_object = None
        logger.info("BACnet connection closed")


class AsyncBACnetClient:
    """Async version of BACnet client for async operations."""

    def __init__(
        self,
        device_ip: str = "255.255.255.255",
        device_port: int = 47808,
        local_device_ip: Optional[str] = None,
        timeout: float = 5.0,
    ):
        """Initialize the async BACnet client."""
        self.client = BACnetClient(
            device_ip=device_ip,
            device_port=device_port,
            local_device_ip=local_device_ip,
            timeout=timeout,
        )

    async def connect(self) -> bool:
        """Connect to the BACnet network asynchronously."""
        return await asyncio.to_thread(self.client.connect)

    async def discover_devices(self) -> List[Dict[str, Any]]:
        """Discover BACnet devices asynchronously."""
        return await asyncio.to_thread(self.client.discover_devices)

    async def read_property(
        self,
        device_id: int,
        object_type: str,
        object_instance: int,
        property_id: str,
    ) -> Optional[Any]:
        """Read a property asynchronously."""
        return await asyncio.to_thread(
            self.client.read_property,
            device_id,
            object_type,
            object_instance,
            property_id,
        )

    async def close(self):
        """Close the connection asynchronously."""
        await asyncio.to_thread(self.client.close)