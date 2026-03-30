"""Prometheus metrics collector for BACnet data."""

import logging
from typing import Any, Dict, List, Optional
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, Info, generate_latest, CONTENT_TYPE_LATEST
from prometheus_client.registry import REGISTRY

logger = logging.getLogger(__name__)


class BACnetMetricsCollector:
    """Collects and exposes BACnet metrics via Prometheus."""

    # Common BACnet object types and their metric mappings
    OBJECT_TYPE_METRICS = {
        'analog-input': {
            'present-value': ('gauge', 'analog_input_present_value', 'Present value of analog input'),
            'status-flags': ('gauge', 'analog_input_status_flags', 'Status flags of analog input'),
            'reliability': ('gauge', 'analog_input_reliability', 'Reliability of analog input'),
            'engineer-units': ('info', 'analog_input_engineer_units', 'Engineer units of analog input'),
        },
        'analog-output': {
            'present-value': ('gauge', 'analog_output_present_value', 'Present value of analog output'),
            'status-flags': ('gauge', 'analog_output_status_flags', 'Status flags of analog output'),
            'reliability': ('gauge', 'analog_output_reliability', 'Reliability of analog output'),
        },
        'analog-value': {
            'present-value': ('gauge', 'analog_value_present_value', 'Present value of analog value'),
            'status-flags': ('gauge', 'analog_value_status_flags', 'Status flags of analog value'),
            'reliability': ('gauge', 'analog_value_reliability', 'Reliability of analog value'),
        },
        'binary-input': {
            'present-value': ('gauge', 'binary_input_present_value', 'Present value of binary input'),
            'status-flags': ('gauge', 'binary_input_status_flags', 'Status flags of binary input'),
            'reliability': ('gauge', 'binary_input_reliability', 'Reliability of binary input'),
        },
        'binary-output': {
            'present-value': ('gauge', 'binary_output_present_value', 'Present value of binary output'),
            'status-flags': ('gauge', 'binary_output_status_flags', 'Status flags of binary output'),
            'reliability': ('gauge', 'binary_output_reliability', 'Reliability of binary output'),
        },
        'binary-value': {
            'present-value': ('gauge', 'binary_value_present_value', 'Present value of binary value'),
            'status-flags': ('gauge', 'binary_value_status_flags', 'Status flags of binary value'),
            'reliability': ('gauge', 'binary_value_reliability', 'Reliability of binary value'),
        },
        'multi-state-input': {
            'present-value': ('gauge', 'multistate_input_present_value', 'Present value of multi-state input'),
            'status-flags': ('gauge', 'multistate_input_status_flags', 'Status flags of multi-state input'),
            'reliability': ('gauge', 'multistate_input_reliability', 'Reliability of multi-state input'),
        },
        'multi-state-output': {
            'present-value': ('gauge', 'multistate_output_present_value', 'Present value of multi-state output'),
            'status-flags': ('gauge', 'multistate_output_status_flags', 'Status flags of multi-state output'),
            'reliability': ('gauge', 'multistate_output_reliability', 'Reliability of multi-state output'),
        },
        'device': {
            'system-status': ('info', 'device_system_status', 'System status of device'),
            'object-name': ('info', 'device_object_name', 'Object name of device'),
            'vendor-name': ('info', 'device_vendor_name', 'Vendor name of device'),
            'model-name': ('info', 'device_model_name', 'Model name of device'),
        },
    }

    def __init__(self, registry: Optional[CollectorRegistry] = None):
        """
        Initialize the BACnet metrics collector.

        Args:
            registry: Prometheus collector registry (uses default if None)
        """
        self.registry = registry or REGISTRY
        self._metrics: Dict[str, Any] = {}
        self._labels: List[str] = ['device_id', 'object_name', 'object_type', 'object_instance']
        self._initialize_metrics()

    def _initialize_metrics(self):
        """Initialize Prometheus metrics."""
        # Exporter metrics
        self._metrics['exporter_scrape_duration'] = Histogram(
            'bacnet_exporter_scrape_duration_seconds',
            'Duration of BACnet scrape in seconds',
            registry=self.registry,
        )

        self._metrics['exporter_scrape_total'] = Counter(
            'bacnet_exporter_scrape_total',
            'Total number of scrapes performed',
            registry=self.registry,
        )

        self._metrics['exporter_scrape_errors_total'] = Counter(
            'bacnet_exporter_scrape_errors_total',
            'Total number of scrape errors',
            registry=self.registry,
        )

        self._metrics['exporter_objects_total'] = Gauge(
            'bacnet_exporter_objects_total',
            'Total number of BACnet objects being monitored',
            registry=self.registry,
        )

        self._metrics['exporter_devices_total'] = Gauge(
            'bacnet_exporter_devices_total',
            'Total number of BACnet devices being monitored',
            registry=self.registry,
        )

        # BACnet connection metrics
        self._metrics['connection_active'] = Gauge(
            'bacnet_connection_active',
            'Whether BACnet connection is active (1=active, 0=inactive)',
            registry=self.registry,
        )

        # Generic BACnet object metrics (will be dynamically populated)
        self._metrics['bacnet_object_present_value'] = Gauge(
            'bacnet_object_present_value',
            'Present value of BACnet object',
            self._labels,
            registry=self.registry,
        )

        self._metrics['bacnet_object_reliability'] = Gauge(
            'bacnet_object_reliability',
            'Reliability status of BACnet object',
            self._labels,
            registry=self.registry,
        )

        self._metrics['bacnet_object_status_flags'] = Gauge(
            'bacnet_object_status_flags',
            'Status flags of BACnet object',
            self._labels,
            registry=self.registry,
        )

        self._metrics['bacnet_object_event_state'] = Gauge(
            'bacnet_object_event_state',
            'Event state of BACnet object',
            self._labels,
            registry=self.registry,
        )

        # Device info metrics
        self._metrics['bacnet_device_info'] = Info(
            'bacnet_device_info',
            'Information about BACnet devices',
            ['device_id', 'object_name', 'vendor_name', 'model_name'],
            registry=self.registry,
        )

    def collect_device_info(
        self,
        device_id: int,
        object_name: str,
        vendor_name: str,
        model_name: str,
    ):
        """
        Collect device information.

        Args:
            device_id: BACnet device ID
            object_name: Device object name
            vendor_name: Vendor name
            model_name: Model name
        """
        self._metrics['bacnet_device_info'].info({
            'device_id': str(device_id),
            'object_name': object_name,
            'vendor_name': vendor_name,
            'model_name': model_name,
        })

    def collect_object_metric(
        self,
        device_id: int,
        object_name: str,
        object_type: str,
        object_instance: int,
        property_id: str,
        value: Any,
    ):
        """
        Collect a metric for a BACnet object property.

        Args:
            device_id: BACnet device ID
            object_name: Object name
            object_type: Object type
            object_instance: Object instance number
            property_id: Property ID
            value: Property value
        """
        labels = {
            'device_id': str(device_id),
            'object_name': object_name,
            'object_type': object_type,
            'object_instance': str(object_instance),
        }

        # Map property IDs to metric names
        property_to_metric = {
            'present-value': 'bacnet_object_present_value',
            'reliability': 'bacnet_object_reliability',
            'status-flags': 'bacnet_object_status_flags',
            'event-state': 'bacnet_object_event_state',
        }

        metric_name = property_to_metric.get(property_id)
        if metric_name and metric_name in self._metrics:
            try:
                # Convert value to float if possible
                numeric_value = self._convert_to_numeric(value)
                if numeric_value is not None:
                    self._metrics[metric_name].labels(**labels).set(numeric_value)
            except Exception as e:
                logger.debug(f"Error setting metric {metric_name} for {object_name}: {e}")

    def _convert_to_numeric(self, value: Any) -> Optional[float]:
        """
        Convert a value to numeric (float).

        Args:
            value: Value to convert

        Returns:
            Numeric value or None if conversion failed
        """
        if value is None:
            return None

        if isinstance(value, (int, float)):
            return float(value)

        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None

        # Handle BACnet-specific types
        if hasattr(value, 'value'):
            return self._convert_to_numeric(value.value)

        return None

    def collect_object_data(
        self,
        device_id: int,
        object_type: str,
        object_instance: int,
        properties: Dict[str, Any],
    ):
        """
        Collect all properties for a BACnet object.

        Args:
            device_id: BACnet device ID
            object_type: Object type
            object_instance: Object instance number
            properties: Dictionary of property IDs to values
        """
        object_name = properties.get('object-name', f'{object_type}:{object_instance}')

        # Get device info
        vendor_name = properties.get('vendor-name', '')
        model_name = properties.get('model-name', '')
        if vendor_name or model_name:
            self.collect_device_info(device_id, object_name, vendor_name, model_name)

        # Collect each property
        for property_id, value in properties.items():
            if property_id not in ['object-name', 'object-type', 'object-instance', 'vendor-name', 'model-name']:
                self.collect_object_metric(device_id, object_name, object_type, object_instance, property_id, value)

    def set_connection_status(self, active: bool):
        """
        Set the BACnet connection status.

        Args:
            active: Whether the connection is active
        """
        self._metrics['connection_active'].set(1 if active else 0)

    def set_objects_count(self, count: int):
        """
        Set the total number of BACnet objects being monitored.

        Args:
            count: Number of objects
        """
        self._metrics['exporter_objects_total'].set(count)

    def set_devices_count(self, count: int):
        """
        Set the total number of BACnet devices being monitored.

        Args:
            count: Number of devices
        """
        self._metrics['exporter_devices_total'].set(count)

    def increment_scrape_total(self):
        """Increment the total scrape counter."""
        self._metrics['exporter_scrape_total'].inc()

    def increment_scrape_errors(self):
        """Increment the scrape errors counter."""
        self._metrics['exporter_scrape_errors_total'].inc()

    def get_latest_metrics(self) -> bytes:
        """
        Get the latest metrics in Prometheus format.

        Returns:
            Metrics in Prometheus text format
        """
        return generate_latest(self.registry)

    def get_metrics_text(self) -> str:
        """
        Get the latest metrics as text.

        Returns:
            Metrics in Prometheus text format
        """
        return self.get_latest_metrics().decode('utf-8')


class CustomBACnetMetricsCollector:
    """
    Custom metrics collector for specific BACnet objects.
    Allows defining custom metric mappings for specific objects.
    """

    def __init__(self, registry: Optional[CollectorRegistry] = None):
        """
        Initialize the custom metrics collector.

        Args:
            registry: Prometheus collector registry (uses default if None)
        """
        self.registry = registry or REGISTRY
        self._custom_metrics: Dict[str, Any] = {}
        self._custom_mappings: Dict[str, Dict[str, Any]] = {}

    def register_metric(
        self,
        name: str,
        documentation: str,
        metric_type: str = 'gauge',
        labels: Optional[List[str]] = None,
    ):
        """
        Register a custom metric.

        Args:
            name: Metric name
            documentation: Metric documentation
            metric_type: Type of metric ('gauge', 'counter', 'histogram')
            labels: Optional list of label names
        """
        labels = labels or []

        if metric_type == 'gauge':
            metric = Gauge(name, documentation, labels, registry=self.registry)
        elif metric_type == 'counter':
            metric = Counter(name, documentation, labels, registry=self.registry)
        elif metric_type == 'histogram':
            metric = Histogram(name, documentation, labels, registry=self.registry)
        else:
            raise ValueError(f"Unknown metric type: {metric_type}")

        self._custom_metrics[name] = metric

    def collect(
        self,
        metric_name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None,
    ):
        """
        Collect a custom metric value.

        Args:
            metric_name: Name of the metric to collect
            value: Value to collect
            labels: Optional dictionary of label values
        """
        if metric_name not in self._custom_metrics:
            logger.warning(f"Metric '{metric_name}' not registered")
            return

        metric = self._custom_metrics[metric_name]
        labels = labels or {}

        try:
            if labels:
                metric.labels(**labels).set(value)
            else:
                metric.set(value)
        except Exception as e:
            logger.debug(f"Error collecting metric {metric_name}: {e}")