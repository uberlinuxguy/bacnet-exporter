"""Allow running the package as a module: python -m bacnet_exporter"""

from .exporter import main

if __name__ == '__main__':
    main()