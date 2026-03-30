"""Main BACnet Prometheus exporter."""

import argparse
import asyncio
import logging
import signal
import sys
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from .client import BACnetClient, AsyncBACnetClient
from .metrics import BACnetMetricsCollector
from .config import ConfigLoader, ExporterConfig, setup_logging

logger = logging.getLogger(__name__)


class MetricsHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Prometheus metrics."""

    def __init__(self, *args, metrics_collector: BACnetMetricsCollector, **kwargs):
        self.metrics_collector = metrics_collector
        super().__init__(*args, **kwargs)

    def do_GET(self):
        """Handle GET requests."""
        parsed_path = urlparse(self.path)

        if parsed_path.path == '/metrics':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
            self.end_headers()
            metrics = self.metrics_collector.get_latest_metrics()
            self.wfile.write(metrics)
        elif parsed_path.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"status": "healthy"}')
        elif parsed_path.path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            html = b'''
            <!DOCTYPE html>
            <html>
            <head>
                <title>BACnet Prometheus Exporter</title>
            </head>
            <body>
                <h1>BACnet Prometheus Exporter</h1>
                <ul>
                    <li><a href="/metrics">Metrics</a></li>
                    <li><a href="/health">Health Check</a></li>
                </ul>
            </body>
            </html>
            '''
            self.wfile.write(html)
        else:
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"error": "Not found"}')

    def log_message(self, format, *args):
        """Log HTTP requests."""
        logger.debug(f"{self.address_string()} - {format % args}")


class BACnetExporter:
    """Main BACnet Prometheus exporter."""

    def __init__(self, config: ExporterConfig):
        """
        Initialize the BACnet exporter.

        Args:
            config: Exporter configuration
        """
        self.config = config
        self.bacnet_client: Optional[BACnetClient] = None
        self.metrics_collector = BACnetMetricsCollector()
        self.http_server: Optional[HTTPServer] = None
        self._running = False
        self._scrape_task: Optional[asyncio.Task] = None
        self._discovered_devices: Dict[int, Dict[str, Any]] = {}

    def setup(self):
        """Set up the exporter."""
        logger.info("Setting up BACnet exporter...")

        # Create BACnet client
        self.bacnet_client = BACnetClient(
            device_ip=self.config.bacnet_broadcast_address,
            device_port=self.config.bacnet_port,
            local_device_ip=self.config.bacnet_local_device_ip,
            timeout=self.config.bacnet_timeout,
        )

        # Connect to BACnet network
        if self.bacnet_client.connect():
            self.metrics_collector.set_connection_status(True)
            logger.info("Connected to BACnet network")

            # Discover devices if enabled
            if self.config.auto_discover:
                self._discover_devices()
        else:
            self.metrics_collector.set_connection_status(False)
            logger.warning("Failed to connect to BACnet network")

        # Set device count
        device_count = len(self.config.devices) + len(self._discovered_devices)
        self.metrics_collector.set_devices_count(device_count)

    def _discover_devices(self):
        """Discover BACnet devices and their points on the network."""
        logger.info("Discovering BACnet devices...")

        if self.bacnet_client:
            devices = self.bacnet_client.discover_devices()
            for device in devices:
                device_id = device.get('device_id') or device.get('object_identifier')
                if device_id:
                    self._discovered_devices[device_id] = device
                    logger.info(f"Discovered device: {device_id} - {device.get('object_name', 'Unknown')}")

                    # Discover points on this device
                    self._discover_device_points(device_id)

            logger.info(f"Discovered {len(self._discovered_devices)} devices")

    def _discover_device_points(self, device_id: int):
        """Discover all points on a specific device."""
        logger.info(f"Discovering points on device {device_id}...")

        if self.bacnet_client:
            try:
                points = self.bacnet_client.discover_points(device_id)
                logger.info(f"Found {len(points)} points on device {device_id}")

                for point in points:
                    obj_type = point.get('object_type', 'unknown')
                    obj_instance = point.get('object_instance', 0)
                    present_value = point.get('properties', {}).get('present-value', 'N/A')
                    description = point.get('properties', {}).get('description', 'No description')
                    logger.info(f"  - {obj_type}:{obj_instance} = {present_value} ({description})")

            except Exception as e:
                logger.error(f"Error discovering points on device {device_id}: {e}")

    def _scrape_metrics(self):
        """Scrape metrics from BACnet devices."""
        start_time = time.time()

        try:
            self.metrics_collector.increment_scrape_total()

            if not self.bacnet_client:
                logger.warning("BACnet client not initialized")
                return

            total_objects = 0

            # Scrape configured devices
            for device_config in self.config.devices:
                device_id = device_config.device_id
                logger.debug(f"Scraping device {device_id}")

                if device_config.objects:
                    for obj_config in device_config.objects:
                        object_type = obj_config.object_type
                        object_instance = obj_config.object_instance
                        properties = obj_config.properties

                        result = self.bacnet_client.read_multiple_properties(
                            device_id=device_id,
                            object_type=object_type,
                            object_instance=object_instance,
                            property_ids=properties,
                        )

                        if result:
                            self.metrics_collector.collect_object_data(
                                device_id=device_id,
                                object_type=object_type,
                                object_instance=object_instance,
                                properties=result,
                            )
                            total_objects += 1

            # Auto-discover and scrape points from discovered devices
            for device_id, device_info in self._discovered_devices.items():
                logger.debug(f"Scraping discovered device {device_id}")

                # Discover and scrape all points on this device
                points = self.bacnet_client.discover_points(device_id)

                for point in points:
                    properties = point.get('properties', {})
                    if properties:
                        self.metrics_collector.collect_object_data(
                            device_id=device_id,
                            object_type=point.get('object_type', 'unknown'),
                            object_instance=point.get('object_instance', 0),
                            properties=properties,
                        )
                        total_objects += 1

            self.metrics_collector.set_objects_count(total_objects)

            duration = time.time() - start_time
            self.metrics_collector._metrics['exporter_scrape_duration'].observe(duration)
            logger.debug(f"Scrape completed in {duration:.3f}s, {total_objects} objects from {len(self._discovered_devices)} devices")

        except Exception as e:
            logger.error(f"Error during scrape: {e}")
            self.metrics_collector.increment_scrape_errors()

    def start_http_server(self):
        """Start the HTTP server for metrics."""
        handler = lambda *args, **kwargs: MetricsHandler(
            *args,
            metrics_collector=self.metrics_collector,
            **kwargs
        )

        self.http_server = HTTPServer(
            (self.config.prometheus_host, self.config.prometheus_port),
            handler,
        )

        logger.info(f"Starting HTTP server on {self.config.prometheus_host}:{self.config.prometheus_port}")
        logger.info(f"Metrics available at http://{self.config.prometheus_host}:{self.config.prometheus_port}/metrics")

        return self.http_server

    def run(self):
        """Run the exporter."""
        self._running = True

        # Set up signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        # Start HTTP server
        self.start_http_server()

        # Start HTTP server in a separate thread
        import threading
        server_thread = threading.Thread(target=self._run_http_server, daemon=True)
        server_thread.start()

        # Initial scrape
        self._scrape_metrics()

        # Run periodic scrapes
        logger.info(f"Starting periodic scrapes every {self.config.scrape_interval}s")

        while self._running:
            time.sleep(self.config.scrape_interval)
            if self._running:
                self._scrape_metrics()

    def _run_http_server(self):
        """Run the HTTP server."""
        if self.http_server:
            self.http_server.serve_forever()

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.stop()

    def stop(self):
        """Stop the exporter."""
        self._running = False

        if self.http_server:
            self.http_server.shutdown()

        if self.bacnet_client:
            self.bacnet_client.close()

        logger.info("Exporter stopped")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='BACnet Prometheus Exporter',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  # Run with default configuration
  python -m bacnet_exporter

  # Run with configuration file
  python -m bacnet_exporter --config config.json

  # Run with environment variables
  BACNET_PORT=47808 PROMETHEUS_PORT=9090 python -m bacnet_exporter

Environment Variables:
  BACNET_BROADCAST_ADDRESS  BACnet broadcast address (default: 255.255.255.255)
  BACNET_PORT               BACnet port (default: 47808)
  BACNET_TIMEOUT            BACnet timeout in seconds (default: 5.0)
  BACNET_LOCAL_DEVICE_IP    Local device IP address (optional)
  PROMETHEUS_HOST           Prometheus metrics host (default: 0.0.0.0)
  PROMETHEUS_PORT           Prometheus metrics port (default: 8080)
  PROMETHEUS_METRICS_PATH   Prometheus metrics path (default: /metrics)
  SCRAPE_INTERVAL           Scrape interval in seconds (default: 15)
  SCRAPE_TIMEOUT            Scrape timeout in seconds (default: 10)
  AUTO_DISCOVER             Enable auto-discovery (default: false)
  LOG_LEVEL                 Logging level (default: INFO)
        ''',
    )

    parser.add_argument(
        '-c', '--config',
        type=str,
        help='Path to configuration file (JSON or YAML)',
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose logging',
    )
    parser.add_argument(
        '--version',
        action='version',
        version='%(prog)s 1.0.0',
    )

    args = parser.parse_args()

    # Load configuration
    config_loader = ConfigLoader()
    config = config_loader.load(config_path=args.config)

    # Override log level if verbose
    if args.verbose:
        config.log_level = 'DEBUG'

    # Set up logging
    setup_logging(config)

    # Create and run exporter
    exporter = BACnetExporter(config)
    exporter.setup()
    exporter.run()


if __name__ == '__main__':
    main()