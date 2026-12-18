"""NexusIQ Enterprise AI Intelligence & Autonomous Operations Platform."""

import asyncio
import sys

# psycopg async mode on Windows requires SelectorEventLoop instead of the default ProactorEventLoop
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

__version__ = "0.1.0"
