"""Configuration module for BACnet Prometheus exporter."""

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


class BACnetDeviceConfig(BaseModel):
    """Configuration for a single BACnet device."""

    device_id: int = Field(..., description="BACnet device ID")
    ip_address: str = Field(..., description="IP address of the device")
    port: int = Field(default=47808, description="BACnet port")
    name: str = Field(default="", description="Human-readable device name")
    objects: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of objects to monitor on this device"
    )

    @field_validator('port')
    @classmethod
    def validate_port(cls, v: int) -> int:
        if v < 1 or v > 65535:
            raise ValueError('Port must be between 1 and 65535')
        return v


class ObjectConfig(BaseModel):
    """Configuration for a BACnet object to monitor."""

    object_type: str = Field(..., description="BACnet object type (e.g., 'analog-input')")
    object_instance: int = Field(..., description="Object instance number")
    properties: List[str] = Field(
        default=['present-value'],
        description="List of properties to read"
    )
    metric_name: Optional[str] = Field(
        None,
        description="Custom metric name (defaults to object_type_object_instance_property)"
    )
    labels: Dict[str, str] = Field(
        default_factory=dict,
        description="Additional labels to add to the metric"
    )


class ExporterConfig(BaseModel):
    """Main configuration for the BACnet Prometheus exporter."""

    # BACnet network settings
    bacnet_broadcast_address: str = Field(
        default="255.255.255.255",
        description="BACnet broadcast address for device discovery"
    )
    bacnet_port: int = Field(
        default=47808,
        description="BACnet port (default 47808 for BACnet/IP)"
    )
    bacnet_timeout: float = Field(
        default=5.0,
        description="Timeout for BACnet operations in seconds"
    )
    bacnet_local_device_ip: Optional[str] = Field(
        None,
        description="Local device IP address (optional)"
    )

    # Prometheus settings
    prometheus_host: str = Field(
        default="0.0.0.0",
        description="Host to bind the Prometheus metrics server"
    )
    prometheus_port: int = Field(
        default=8080,
        description="Port to expose Prometheus metrics"
    )
    prometheus_metrics_path: str = Field(
        default="/metrics",
        description="Path for Prometheus metrics endpoint"
    )

    # Scrape settings
    scrape_interval: int = Field(
        default=15,
        description="Interval between scrapes in seconds"
    )
    scrape_timeout: int = Field(
        default=10,
        description="Timeout for each scrape in seconds"
    )

    # Device settings
    devices: List[BACnetDeviceConfig] = Field(
        default_factory=list,
        description="List of BACnet devices to monitor"
    )
    auto_discover: bool = Field(
        default=False,
        description="Enable automatic device discovery"
    )

    # Logging settings
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )
    log_format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Logging format string"
    )

    # Model settings
    class Config:
        env_prefix = "BACNET_"
        env_nested_delimiter = "__"
        extra = "ignore"


class ConfigLoader:
    """Loader for BACnet exporter configuration."""

    def __init__(self):
        """Initialize the configuration loader."""
        self.config: Optional[ExporterConfig] = None

    def load_from_file(self, path: str) -> ExporterConfig:
        """
        Load configuration from a JSON or YAML file.

        Args:
            path: Path to the configuration file

        Returns:
            Loaded configuration
        """
        config_path = Path(path)

        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

        content = config_path.read_text()

        if config_path.suffix == '.json':
            data = json.loads(content)
        elif config_path.suffix in ('.yaml', '.yml'):
            try:
                import yaml
                data = yaml.safe_load(content)
            except ImportError:
                raise ImportError("PyYAML is required for YAML configuration files")
        else:
            raise ValueError(f"Unsupported configuration file format: {config_path.suffix}")

        config = ExporterConfig(**data)
        self.config = config
        return config

    def load_from_env(self) -> ExporterConfig:
        """
        Load configuration from environment variables.

        Returns:
            Loaded configuration
        """
        config = ExporterConfig()

        # Override with environment variables
        if value := os.getenv('BACNET_BROADCAST_ADDRESS'):
            config.bacnet_broadcast_address = value
        if value := os.getenv('BACNET_PORT'):
            config.bacnet_port = int(value)
        if value := os.getenv('BACNET_TIMEOUT'):
            config.bacnet_timeout = float(value)
        if value := os.getenv('BACNET_LOCAL_DEVICE_IP'):
            config.bacnet_local_device_ip = value

        if value := os.getenv('PROMETHEUS_HOST'):
            config.prometheus_host = value
        if value := os.getenv('PROMETHEUS_PORT'):
            config.prometheus_port = int(value)
        if value := os.getenv('PROMETHEUS_METRICS_PATH'):
            config.prometheus_metrics_path = value

        if value := os.getenv('SCRAPE_INTERVAL'):
            config.scrape_interval = int(value)
        if value := os.getenv('SCRAPE_TIMEOUT'):
            config.scrape_timeout = int(value)

        if value := os.getenv('AUTO_DISCOVER'):
            config.auto_discover = value.lower() in ('true', '1', 'yes')

        if value := os.getenv('LOG_LEVEL'):
            config.log_level = value.upper()

        self.config = config
        return config

    def load(
        self,
        config_path: Optional[str] = None,
        use_env: bool = True,
    ) -> ExporterConfig:
        """
        Load configuration from file and/or environment variables.

        Args:
            config_path: Optional path to configuration file
            use_env: Whether to override with environment variables

        Returns:
            Loaded configuration
        """
        if config_path:
            config = self.load_from_file(config_path)
        else:
            config = ExporterConfig()

        if use_env:
            # Override with environment variables
            if value := os.getenv('BACNET_BROADCAST_ADDRESS'):
                config.bacnet_broadcast_address = value
            if value := os.getenv('BACNET_PORT'):
                config.bacnet_port = int(value)
            if value := os.getenv('BACNET_TIMEOUT'):
                config.bacnet_timeout = float(value)
            if value := os.getenv('BACNET_LOCAL_DEVICE_IP'):
                config.bacnet_local_device_ip = value

            if value := os.getenv('PROMETHEUS_HOST'):
                config.prometheus_host = value
            if value := os.getenv('PROMETHEUS_PORT'):
                config.prometheus_port = int(value)
            if value := os.getenv('PROMETHEUS_METRICS_PATH'):
                config.prometheus_metrics_path = value

            if value := os.getenv('SCRAPE_INTERVAL'):
                config.scrape_interval = int(value)
            if value := os.getenv('SCRAPE_TIMEOUT'):
                config.scrape_timeout = int(value)

            if value := os.getenv('AUTO_DISCOVER'):
                config.auto_discover = value.lower() in ('true', '1', 'yes')

            if value := os.getenv('LOG_LEVEL'):
                config.log_level = value.upper()

        self.config = config
        return config

    def get(self) -> Optional[ExporterConfig]:
        """
        Get the loaded configuration.

        Returns:
            Loaded configuration or None if not loaded
        """
        return self.config


def create_default_config() -> ExporterConfig:
    """
    Create a default configuration.

    Returns:
        Default configuration
    """
    return ExporterConfig()


def setup_logging(config: ExporterConfig):
    """
    Set up logging based on configuration.

    Args:
        config: Exporter configuration
    """
    log_level = getattr(logging, config.log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=log_level,
        format=config.log_format,
    )

    logger.info(f"Logging configured with level: {config.log_level}")